"""Build local content-addressed Linux images from retained native inputs."""
import os
from pathlib import Path
import re
import shutil
import subprocess

import trials


def copy_binary(root, source, target):
    output = root / target.lstrip('/')
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path(source).resolve(), output)
    with Path(source).open('rb') as stream:
        if stream.read(4) != b'\x7fELF':
            return
    reply = subprocess.run(['ldd', str(Path(source).resolve())], text=True, capture_output=True)
    if reply.returncode and 'not a dynamic executable' not in reply.stderr + reply.stdout and 'statically linked' not in reply.stdout:
        raise ValueError('Cannot identify native image dependencies')
    for value in re.findall(r'/[^\s()]+', reply.stdout):
        path = Path(value)
        if path.is_file():
            copied = root / value.lstrip('/')
            copied.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path.resolve(), copied)


def stage_base(destination):
    if os.name == 'nt':
        raise ValueError('Build on Linux; Windows Docker Desktop can load the qualified Linux image')
    node, npm, _ = trials.toolchain()
    context = destination / 'image'
    root = context / 'rootfs'
    root.mkdir(parents=True)
    copy_binary(root, node, '/usr/local/bin/node')
    copy_binary(root, '/bin/sh', '/bin/sh')
    copy_binary(root, '/bin/bash', '/bin/bash')
    for program in ('cat', 'ls', 'sed', 'grep', 'find', 'cp', 'rm', 'mkdir', 'mv', 'touch', 'head', 'tail',
                    'wc', 'sort', 'uniq', 'cut', 'tr', 'xargs', 'chmod', 'pwd', 'readlink', 'realpath',
                    'env', 'uname', 'printf', 'date', 'stat', 'tee', 'timeout', 'dirname', 'basename', 'git'):
        source = shutil.which(program)
        if source is None:
            raise ValueError('Required pinned-image shell utility is absent: ' + program)
        copy_binary(root, source, '/usr/bin/' + program)
    git_helpers = Path(subprocess.check_output(['git', '--exec-path'], text=True).strip())
    for source in sorted(git_helpers.iterdir()):
        if source.is_file():
            copy_binary(root, source, '/usr/lib/git-core/' + source.name)
    templates = Path('/usr/share/git-core/templates')
    if templates.is_dir():
        shutil.copytree(templates, root / 'usr/share/git-core/templates')
    npm_root = Path(subprocess.check_output([npm, 'root', '-g'], text=True).strip()) / 'npm'
    shutil.copytree(npm_root, root / 'usr/local/lib/node_modules/npm')
    npm_entry = root / 'usr/local/bin/npm'
    npm_entry.write_text("#!/usr/local/bin/node\nrequire('/usr/local/lib/node_modules/npm/bin/npm-cli.js');\n")
    npm_entry.chmod(0o755)
    for path in ('tmp', 'cache', 'workspace', 'codex', 'home/agent'):
        (root / path).mkdir(parents=True, exist_ok=True)
    uid = os.getuid() if os.getuid() != 0 else 10001
    gid = os.getgid() if os.getgid() != 0 else 10001
    (root / 'etc').mkdir()
    (root / 'etc/passwd').write_text(f'trial:x:{uid}:{gid}:Isolated trial:/home/agent:/bin/sh\n')
    (root / 'etc/group').write_text(f'trial:x:{gid}:\n')
    certificates = Path('/etc/ssl/certs/ca-certificates.crt')
    if certificates.is_file():
        target = root / 'etc/ssl/certs/ca-certificates.crt'
        target.parent.mkdir(parents=True)
        shutil.copyfile(certificates, target)
    return context, root


def finish(context, destination, role):
    if role not in ('production', 'synthetic'):
        raise ValueError('Unknown image role')
    (context / 'Dockerfile').write_text('FROM scratch\nCOPY rootfs/ /\nLABEL org.deploom.codex-trials="' + role + '"\n')
    subprocess.run(['docker', 'build', '--network=none', '--iidfile', str(destination / 'image-id'), str(context)], check=True)
    return (destination / 'image-id').read_text().strip()
