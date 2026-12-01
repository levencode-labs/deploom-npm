"""Run registered external trials inside disposable Linux Docker containers.

Registration and the synthetic CI probe make no model requests. A real attempt
requires the separate --execute-paid-run switch and an operator-provided auth
file. Docker isolates the writable project from the evaluator and ledger; it is
not a provider spending cap or a hostile-code security certification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import secrets
import shutil
import stat
import subprocess
import tempfile
import time

import trials
import usage

HERE = Path(__file__).resolve().parent
RUNTIME_MANIFEST = 'runtime-manifest.json'
MAX_REPLY = 2 * 1024 * 1024
ARTIFACTS = {'npmArchiveSha256', 'mcpWheelSha256', 'knowledgeIndexSha256'}
RUNTIME_IDENTITIES = ARTIFACTS | {'skillBundleSha256', 'mcpCommit', 'coreCommit'}
BINARIES = {'node': '/usr/local/bin/node', 'npm': '/usr/local/bin/npm', 'codex': '/usr/local/bin/codex'}
SKILL_TARGET = '/home/agent/.agents/skills/deploom-upgrade'
PERMISSION_PROFILE = 'trial-workspace'


def canonical(value):
    return usage.canonical(value)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def regular(path):
    path = Path(path).absolute()
    for ancestor in (path, *path.parents):
        if ancestor.is_symlink() or (hasattr(ancestor, 'is_junction') and ancestor.is_junction()):
            raise ValueError('Linked paths are not accepted')
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('Expected an unshared regular file')
    return path


def dedicated_auth_file(path, prepared, runtime_root):
    auth_file = regular(path).resolve(strict=True)
    if any(auth_file.is_relative_to(root.resolve()) for root in (prepared, runtime_root)):
        raise ValueError('Dedicated auth.json must be separate from the runtime and prepared inputs')
    if os.name != 'nt' and auth_file.stat().st_mode & 0o077:
        raise ValueError('Dedicated auth.json must be private to the operator')
    return auth_file


def relative(value):
    if not isinstance(value, str) or not value or '\\' in value:
        raise ValueError('Expected a portable relative path')
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ('', '.', '..') for part in value.split('/')):
        raise ValueError('Path escapes its registered root')
    return value


def inventory(root, *, exclude=()):
    root = Path(root).absolute()
    if not root.is_dir():
        raise ValueError('Expected an existing directory')
    for path in (root, *root.parents):
        if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
            raise ValueError('Linked directories are not accepted')
    result = {}
    for parent, directories, files in os.walk(root, followlinks=False):
        for name in [*directories, *files]:
            path = Path(parent) / name
            if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
                raise ValueError('Linked bundle or cache entries are not accepted')
        for name in files:
            path = regular(Path(parent) / name)
            key = path.relative_to(root).as_posix()
            if key not in exclude:
                result[key] = digest(path)
    return result


def write_new(path, value):
    with path.open('xb') as stream:
        stream.write(canonical(value))


def read_json(path):
    return json.loads(regular(path).read_bytes())


def skill_contract(root):
    """The distributed MCP scripts/skill_integrity.py contract, not a tar hash."""
    all_files = inventory(root)
    files = {name: value for name, value in all_files.items()
             if '__pycache__' not in PurePosixPath(name).parts and not name.endswith('.pyc')
             and name not in ('contract.json', '.deploom-skill-install.json')}
    text = (root / 'SKILL.md').read_text(encoding='utf-8')
    name = re.search(r'^name: ([a-z0-9-]+)\s*$', text, re.MULTILINE)
    version = re.search(r'\*\*Contract version: (\d+\.\d+\.\d+)\.\*\*', text)
    if not name or not version:
        raise ValueError('Skill name or explicit Contract version marker is absent')
    # This compact serialization is the official Skill bundle identity. It is
    # intentionally different from usage.canonical() and from archive hashing.
    bundle = usage.digest(json.dumps(files, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8'))
    expected = {'schemaVersion': 1, 'name': name.group(1), 'contractVersion': version.group(1),
                'files': files, 'bundleSha256': bundle}
    if read_json(root / 'contract.json') != expected:
        raise ValueError('Skill contract differs from its canonical file inventory')
    return expected


def materialize_runtime(source, destination, receipt_path):
    """Copy reviewed in-root links as ordinary bytes; reject escapes and cycles."""
    source, destination = source.absolute(), destination.absolute()
    if source.is_symlink() or not source.is_dir() or destination.is_relative_to(source):
        raise ValueError('Use a real source directory and a separate new destination')
    root = source.resolve(strict=True)
    source = root
    destination.mkdir(parents=True, exist_ok=False)
    links, files = {}, 0
    def copy(item, target, ancestors):
        nonlocal files
        resolved = item.resolve(strict=True)
        if not resolved.is_relative_to(root):
            raise ValueError('Runtime link escapes the reviewed source root')
        if item.is_symlink():
            links[item.relative_to(source).as_posix()] = resolved.relative_to(root).as_posix()
        if resolved.is_dir():
            if resolved in ancestors:
                raise ValueError('Runtime directory link cycle')
            target.mkdir(exist_ok=True)
            for entry in sorted(resolved.iterdir(), key=lambda p: p.name):
                copy(entry, target / entry.name, ancestors | {resolved})
        elif resolved.is_file():
            files += 1
            if files > 100_000:
                raise ValueError('Runtime materialization exceeds its file bound')
            shutil.copyfile(resolved, target)
            target.chmod(stat.S_IMODE(resolved.stat().st_mode) & 0o777)
        else:
            raise ValueError('Runtime contains a non-file device or socket')
    try:
        copy(source, destination, set())
    except BaseException:
        # Preserve the partial destination for diagnosis; never seal it as valid.
        write_new(receipt_path, {'schema': 1, 'status': 'FAIL', 'source': str(source), 'destination': str(destination)})
        raise
    copied = inventory(destination)
    result = {'schema': 1, 'status': 'PASS', 'source': str(source), 'destination': str(destination),
              'materializedLinks': links, 'files': len(copied), 'filesSha256': usage.digest(canonical(copied))}
    write_new(receipt_path, result)
    return result


def mcp_environment(runtime):
    bins = list(dict.fromkeys(str(PurePosixPath(runtime[key]).parent) for key in ('pythonExecutable', 'helperExecutable')))
    return {'PATH': ':'.join([*bins, '/usr/local/bin', '/usr/bin', '/bin']),
            'DEPLOOM_MCP_LOCAL_CACHE_ONLY': '1', 'DEPLOOM_MCP_MIGRATION_OFFLINE': '1',
            'DEPLOOM_MCP_RECORDS_DIR': '/deploom/' + relative(runtime['recordsDirectory']),
            'DEPLOOM_MCP_OSV_DIR': '/deploom/' + relative(runtime['osvDirectory']),
            'DEPLOOM_MCP_STATE_DIR': '/tmp/deploom-state', 'PYTHONDONTWRITEBYTECODE': '1',
            'DEPLOOM_MCP_KNOWLEDGE_DISABLED': '0', 'DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE': '0',
            'DEPLOOM_MCP_RECORDS_MIRROR_ONLY': '0', 'DEPLOOM_MCP_PRIVATE_SCOPES': ''}


def seal_runtime(root, metadata):
    """Bind reviewed installed files and public archives; do not install anything."""
    description = read_json(metadata)
    if set(description) != {'schema', 'runtimeBinding', 'artifacts', 'mcpCommand', 'pythonExecutable', 'helperExecutable', 'skillDirectory',
                            'recordsDirectory', 'osvDirectory'} or description['schema'] != 1:
        raise ValueError('Unexpected runtime metadata contract')
    binding = description['runtimeBinding']
    if set(binding) != RUNTIME_IDENTITIES:
        raise ValueError('All six runtime identities are required')
    for key, value in binding.items():
        if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{' + ('40' if key.endswith('Commit') else '64') + '}', value):
            raise ValueError('Malformed runtime identity')
    files = inventory(root)
    if RUNTIME_MANIFEST in files:
        raise ValueError('Runtime bundle is already sealed')
    if set(description['artifacts']) != ARTIFACTS:
        raise ValueError('The npm archive, MCP wheel and signed knowledge index are required')
    for key, name in description['artifacts'].items():
        if files.get(relative(name)) != binding[key]:
            raise ValueError('Runtime artifact digest differs from its accepted binding')
    command = description['mcpCommand']
    if (not isinstance(command, list) or not command or len(command) > 20
            or any(not isinstance(arg, str) or len(arg) > 1000 or '\x00' in arg for arg in command)):
        raise ValueError('Invalid fixed MCP command')
    if not command[0].startswith('/deploom/') or command[0][len('/deploom/'):] not in files:
        raise ValueError('MCP executable must be a sealed runtime file')
    skill = relative(description['skillDirectory'])
    if skill + '/SKILL.md' not in files:
        raise ValueError('The sealed Skill must contain SKILL.md')
    if skill_contract(Path(root) / skill)['bundleSha256'] != binding['skillBundleSha256']:
        raise ValueError('Skill bundle inventory differs from the accepted binding')
    for key in ('pythonExecutable', 'helperExecutable'):
        binary = description[key]
        if not isinstance(binary, str) or not binary.startswith('/deploom/') or binary[len('/deploom/'):] not in files:
            raise ValueError('Installed Python and workspace helper must be sealed runtime files')
    python_alias = str(PurePosixPath(description['pythonExecutable']).parent / 'python')[len('/deploom/'):]
    if python_alias not in files:
        raise ValueError('The installed Skill requires a sealed python alias on the with-arm PATH')
    for key in ('recordsDirectory', 'osvDirectory'):
        if not (Path(root) / relative(description[key])).is_dir():
            raise ValueError('Configured offline knowledge directory is absent')
    if not any(name.startswith(description['recordsDirectory'] + '/') and name.endswith('.sqlite') for name in files):
        raise ValueError('A verified offline records SQLite edition is required')
    receipt = {**description, 'files': files, 'filesSha256': usage.digest(canonical(files)),
               'scope': 'Byte identity of reviewed artifacts and installed tree; commit provenance comes from the accepted build receipts'}
    write_new(Path(root) / RUNTIME_MANIFEST, receipt)
    return {'runtimeManifestSha256': digest(Path(root) / RUNTIME_MANIFEST), 'files': len(files)}


def verify_runtime(config, binding):
    if (not isinstance(config.get('runtimeRoot'), str) or not Path(config['runtimeRoot']).is_absolute()
            or not isinstance(config.get('runtimeManifestSha256'), str)
            or not re.fullmatch('[a-f0-9]{64}', config['runtimeManifestSha256'])):
        raise ValueError('Fill the absolute runtime root and exact manifest digest')
    root = Path(config['runtimeRoot']).absolute()
    path = regular(root / RUNTIME_MANIFEST)
    if digest(path) != config['runtimeManifestSha256']:
        raise ValueError('Runtime manifest changed')
    receipt = read_json(path)
    if receipt['runtimeBinding'] != binding:
        raise ValueError('Runtime differs from the ledger registration')
    actual = inventory(root, exclude={RUNTIME_MANIFEST})
    if actual != receipt['files'] or usage.digest(canonical(actual)) != receipt['filesSha256']:
        raise ValueError('Installed runtime tree changed')
    if set(receipt['artifacts']) != ARTIFACTS:
        raise ValueError('Missing runtime artifacts')
    for key, name in receipt['artifacts'].items():
        if actual.get(relative(name)) != binding[key]:
            raise ValueError('Runtime artifact differs from accepted bytes')
    if skill_contract(root / receipt['skillDirectory'])['bundleSha256'] != binding['skillBundleSha256']:
        raise ValueError('Skill canonical inventory differs from accepted binding')
    return root, receipt


def host_environment():
    # No inherited API keys, proxy passwords, Node preloads or Codex configuration.
    allowed = {'PATH', 'Path', 'SYSTEMROOT', 'SystemRoot', 'WINDIR', 'COMSPEC', 'PATHEXT',
               'TEMP', 'TMP', 'TMPDIR', 'HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'LANG', 'LC_ALL'}
    return {key: value for key, value in os.environ.items() if key in allowed}


NATIVE_APPARMOR = 'deploom-codex-native-v1'
NATIVE_POLICY = HERE / 'sandbox_policy'
NATIVE_UID = 1001
BUNDLED_BWRAP = ('/usr/local/lib/node_modules/@openai/codex/node_modules/@openai/codex-linux-x64/'
                 'vendor/x86_64-unknown-linux-musl/codex-resources/bwrap')
SYNTHETIC_AUTH = b'{"OPENAI_API_KEY":"PUBLIC_AUTH_CANARY"}\n'


def native_policy_identity(seccomp):
    return {'seccompSha256': usage.digest(canonical(seccomp)),
            'apparmorProfile': NATIVE_APPARMOR,
            'apparmorSourceSha256': digest(regular(NATIVE_POLICY / 'apparmor.profile'))}


class Docker:
    def __init__(self, config):
        self.config = config
        self.executable = shutil.which('docker')
        if not self.executable:
            raise ValueError('Docker is required; host execution is never a fallback')
        self.image = config.get('image')
        if not isinstance(self.image, str) or not re.fullmatch(r'sha256:[a-f0-9]{64}', self.image):
            raise ValueError('Use a local content-addressed image ID, never a floating tag')
        self.env = host_environment()

    def control(self, args, *, check=True, timeout=30):
        result = subprocess.run([self.executable, *args], env=self.env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=timeout, check=False)
        if len(result.stdout) + len(result.stderr) > MAX_REPLY:
            raise ValueError('Docker control reply exceeded its bound')
        if check and result.returncode:
            # Docker diagnostics can contain operator paths; keep them out of receipts.
            raise ValueError('Docker control failed: ' + args[0])
        return result

    def inspect_image(self, synthetic):
        context = json.loads(self.control(['context', 'inspect']).stdout)
        endpoint = context[0]['Endpoints']['docker']['Host']
        if not endpoint.startswith(('unix://', 'npipe://')):
            raise ValueError('Only a local Docker Engine or Docker Desktop context is supported')
        image = json.loads(self.control(['image', 'inspect', self.image]).stdout)[0]
        if image['Id'] != self.image or image['Os'] != 'linux':
            raise ValueError('The exact local Linux image is required')
        labels = image.get('Config', {}).get('Labels') or {}
        wanted = 'synthetic' if synthetic else 'production'
        if labels.get('org.deploom.codex-trials') != wanted:
            raise ValueError('Synthetic and real-client image roles must not be interchanged')
        if image.get('Config', {}).get('Volumes'):
            raise ValueError('Images with implicit volumes are not accepted')
        for item in image.get('Config', {}).get('Env') or []:
            key = item.split('=', 1)[0].upper()
            if re.search(r'KEY|TOKEN|PASSWORD|SECRET|PROXY|NODE_OPTIONS|NODE_PATH|CODEX_HOME', key):
                raise ValueError('Image contains an unapproved inherited configuration or credential variable')
        return {'id': image['Id'], 'os': image['Os'], 'architecture': image['Architecture'], 'role': wanted}

    def remove(self, name):
        removed = self.control(['rm', '--force', '--volumes', name], check=False)
        remaining = self.control(['container', 'inspect', name], check=False)
        # A daemon error is not proof of removal. Require an explicit not-found reply.
        absent = remaining.returncode != 0 and b'No such' in remaining.stderr
        return {'container': name, 'removed': removed.returncode == 0, 'absent': absent,
                'status': 'PASS' if absent else 'UNKNOWN'}

    def execute(self, argv, *, mounts=(), inputs=b'', network='none', timeout=120,
                environment=None, output_limit=16 * 1024 * 1024, native_sandbox=False):
        if hasattr(os, 'getuid') and os.getuid() == 0:
            raise ValueError('Run Docker trial qualification as a non-root host user; private copies are not made world-writable')
        name = 'deploom-trial-' + secrets.token_hex(12)
        uid = os.getuid() if hasattr(os, 'getuid') else 10001
        gid = os.getgid() if hasattr(os, 'getgid') else 10001
        flags = ['create', '--pull', 'never', '--name', name, '--label', 'org.deploom.trial=' + name,
                 '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                 '--user', f'{uid}:{gid}', '--network', network, '--pids-limit', '128',
                 '--memory', '2g', '--cpus', '2', '--workdir', '/workspace', '--interactive',
                 '--tmpfs', '/tmp:rw,nosuid,nodev,size=134217728,mode=1777',
                 '--tmpfs', '/home/agent:rw,nosuid,nodev,size=67108864,mode=1777',
                 '--tmpfs', '/codex:rw,nosuid,nodev,size=67108864,mode=1777']
        security_options = ['no-new-privileges']
        if native_sandbox:
            if platform.system() != 'Linux' or platform.machine() != 'x86_64' or uid != NATIVE_UID:
                raise ValueError('The nested sandbox policy binds the Linux x86_64 host and UID 1001')
            seccomp_path = regular(NATIVE_POLICY / 'seccomp.json')
            seccomp = read_json(seccomp_path)
            for option in ('seccomp=' + str(seccomp_path), 'apparmor=' + NATIVE_APPARMOR):
                flags.extend(['--security-opt', option])
        env = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': '/home/agent', 'CODEX_HOME': '/codex',
               'npm_config_cache': '/cache', 'npm_config_userconfig': '/tmp/empty-npmrc',
               'npm_config_globalconfig': '/tmp/empty-global-npmrc', 'npm_config_audit': 'false',
               'npm_config_fund': 'false', 'npm_config_update_notifier': 'false',
               'npm_config_fetch_retries': '0', 'FORCE_COLOR': '0'}
        if environment:
            permitted = {'FORCE_COLOR', 'PATH', 'DEPLOOM_MCP_LOCAL_CACHE_ONLY', 'DEPLOOM_MCP_MIGRATION_OFFLINE',
                         'DEPLOOM_MCP_RECORDS_DIR', 'DEPLOOM_MCP_OSV_DIR', 'DEPLOOM_MCP_STATE_DIR', 'PYTHONDONTWRITEBYTECODE',
                         'DEPLOOM_MCP_KNOWLEDGE_DISABLED', 'DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE',
                         'DEPLOOM_MCP_RECORDS_MIRROR_ONLY', 'DEPLOOM_MCP_PRIVATE_SCOPES'}
            if set(environment) - permitted:
                raise ValueError('Unexpected container environment override')
            env.update(environment)
        for key, value in env.items():
            flags.extend(['--env', key + '=' + value])
        expected = {}
        for source, target, readonly in mounts:
            source = Path(source).absolute()
            if ',' in str(source) or '\x00' in str(source) or target in expected:
                raise ValueError('Unrepresentable or duplicate Docker mount')
            if not target.startswith('/') or '..' in PurePosixPath(target).parts:
                raise ValueError('Invalid container mount target')
            expected[target] = (str(source), not readonly)
            flags.extend(['--mount', f'type=bind,source={source},target={target}' + (',readonly' if readonly else '')])
        flags.extend(['--entrypoint', argv[0], self.image, *argv[1:]])
        started = time.monotonic()
        refusal = None
        process = None
        created = False
        cleanup = {'status': 'NOT_CREATED'}
        stdout, stderr, output_bytes, exit_code = b'', b'', 0, None
        boundary = None
        try:
            created = True
            self.control(flags)
            state = json.loads(self.control(['container', 'inspect', name]).stdout)[0]
            actual = {entry['Destination']: (entry['Source'], entry['RW']) for entry in state['Mounts'] if entry['Type'] == 'bind'}
            host = state['HostConfig']
            boundary = {key: host.get(key) for key in ('ReadonlyRootfs', 'Privileged', 'CapAdd', 'CapDrop',
                'NetworkMode', 'PidMode', 'IpcMode', 'PidsLimit', 'Memory', 'NanoCpus')}
            boundary['User'] = state['Config'].get('User')
            actual_security = host.get('SecurityOpt') or []
            if native_sandbox:
                profiles = [value.removeprefix('seccomp=') for value in actual_security if value.startswith('seccomp=')]
                if len(profiles) != 1 or json.loads(profiles[0]) != seccomp or state.get('AppArmorProfile') != NATIVE_APPARMOR:
                    raise ValueError('Docker did not apply the reviewed nested sandbox profiles')
                actual_security = [value for value in actual_security if not value.startswith('seccomp=')]
                security_options = ['no-new-privileges', 'apparmor=' + NATIVE_APPARMOR]
                boundary.update(native_policy_identity(seccomp))
            boundary['SecurityOpt'] = actual_security
            if (actual != expected or any(entry['Type'] not in ('bind', 'tmpfs') for entry in state['Mounts'])
                    or host.get('Privileged') or host.get('ReadonlyRootfs') is not True
                    or host.get('CapAdd') or host.get('CapDrop') != ['ALL']
                    or sorted(actual_security) != sorted(security_options)
                    or boundary['User'] != f'{uid}:{gid}' or uid == 0
                    or host.get('PidsLimit') != 128 or host.get('Memory') != 2 * 1024**3
                    or host.get('NanoCpus') != 2 * 10**9
                    or host.get('NetworkMode') != network or host.get('PidMode') == 'host'
                    or host.get('IpcMode') == 'host'):
                raise ValueError('Docker did not apply the requested isolation boundary')
            with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors, tempfile.TemporaryFile() as stdin:
                stdin.write(inputs); stdin.seek(0)
                process = subprocess.Popen([self.executable, 'start', '--attach', '--interactive', name],
                                           env=self.env, stdin=stdin, stdout=output, stderr=errors)
                while process.poll() is None:
                    if time.monotonic() - started > timeout:
                        refusal = 'CONTAINER_DEADLINE'
                        break
                    if os.fstat(output.fileno()).st_size + os.fstat(errors.fileno()).st_size > output_limit:
                        refusal = 'CONTAINER_OUTPUT_LIMIT'
                        break
                    time.sleep(0.02)
                cleanup = self.remove(name)
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=5)
                    refusal = refusal or 'DOCKER_CLIENT_DID_NOT_EXIT'
                output_bytes = os.fstat(output.fileno()).st_size + os.fstat(errors.fileno()).st_size
                if output_bytes > output_limit:
                    refusal = refusal or 'CONTAINER_OUTPUT_LIMIT'
                output.seek(0); errors.seek(0)
                stdout, stderr = output.read(output_limit), errors.read(output_limit)
                exit_code = process.returncode
        finally:
            if created and cleanup['status'] != 'PASS':
                cleanup = self.remove(name)
            if process and process.poll() is None:
                process.kill(); process.wait(timeout=5)
        if cleanup['status'] != 'PASS':
            refusal = refusal or 'CONTAINER_CLEANUP_UNPROVEN'
        row = {'command': argv, 'exitCode': exit_code, 'seconds': round(time.monotonic() - started, 3),
               'stdoutSha256': usage.digest(stdout), 'stderrSha256': usage.digest(stderr),
               'outputBytes': output_bytes, 'cleanup': cleanup, 'network': network}
        row['isolation'] = boundary
        if refusal:
            row['refusal'] = refusal
        return row, stdout, stderr

    def toolchain(self):
        versions = {}
        for key, binary in BINARIES.items():
            row, stdout, _ = self.execute([binary, '--version'], timeout=30)
            if row['exitCode'] != 0 or row.get('refusal'):
                raise ValueError('Cannot qualify container toolchain: ' + key)
            value = stdout.decode('utf-8').strip()
            expected = trials.MANIFEST['toolchain'][key]
            if value != ('v' + expected if key == 'node' else 'codex-cli ' + expected if key == 'codex' else expected):
                raise ValueError('Container ' + key + ' differs from the registered version')
            versions[key] = expected
        return versions


def registration(ledger_dir, configuration, *, synthetic=False):
    ledger = read_json(ledger_dir / 'ledger.json')
    if ledger['attempts']:
        raise ValueError('Register execution before the first attempt')
    config = read_json(configuration)
    if set(config) != {'schema', 'image', 'runtimeRoot', 'runtimeManifestSha256', 'reasoningEffort'} or config['schema'] != 1:
        raise ValueError('Unexpected execution configuration')
    if config['reasoningEffort'] not in ('minimal', 'low', 'medium', 'high', 'xhigh'):
        raise ValueError('Choose an explicit supported reasoning setting')
    runtime_root, runtime = verify_runtime(config, ledger['configuration']['runtimeBinding'])
    docker = Docker(config)
    image = docker.inspect_image(synthetic)
    result = {'schema': 1, 'configuration': config, 'configurationSha256': digest(configuration),
              'planSha256': ledger['planSha256'], 'ledgerConfigurationSha256': ledger['configurationSha256'],
              'image': image, 'toolchain': docker.toolchain(), 'runtimeFilesSha256': runtime['filesSha256'],
              'synthetic': synthetic, 'modelCalls': 0, 'network': 'none'}
    if synthetic:
        result['runtimeReadiness'] = {'status': 'SYNTHETIC_INFRASTRUCTURE_ONLY'}
    else:
        with tempfile.TemporaryDirectory(prefix='deploom-client-probe-') as temporary:
            result['clientReadiness'] = production_cli_readiness(docker, Path(temporary) / 'probe')
        result['runtimeReadiness'] = runtime_readiness(docker, runtime_root, runtime)
    write_new(ledger_dir / 'executor-registration.json', result)
    return result


def permissions_config():
    # Exact Codex 0.165.0 config contract: a named profile extends the built-in
    # workspace policy (including its protected paths and temporary roots).
    # Both standalone sandbox and exec must select this profile. Passing the
    # legacy --sandbox flag to exec would override default_permissions.
    return ('approval_policy = "never"\n'
            'default_permissions = ' + json.dumps(PERMISSION_PROFILE) + '\n'
            '\n[permissions.' + PERMISSION_PROFILE + ']\nextends = ":workspace"\n'
            '\n[permissions.' + PERMISSION_PROFILE + '.workspace_roots]\n'
            '"/workspace" = true\n"/cache" = true\n'
            '\n[permissions.' + PERMISSION_PROFILE + '.filesystem]\n"/codex/auth.json" = "deny"\n'
            '\n[permissions.' + PERMISSION_PROFILE + '.network]\nenabled = false\n')


def exec_command():
    # 0.165.0 exec does not expose --permission-profile. Its session config
    # override selects the same named profile as the no-model sandbox probe.
    # --sandbox would force legacy policy selection; --add-dir would add roots
    # outside the one shared profile, so both overrides are deliberately absent.
    return [BINARIES['codex'], '--ask-for-approval', 'never', 'exec', '--strict-config',
            '-c', 'default_permissions=' + json.dumps(PERMISSION_PROFILE),
            '--json', '--ephemeral', '--skip-git-repo-check', '-C', '/workspace', '-']


def container_config(model, effort, runtime=None):
    text = ('model = ' + json.dumps(model) + '\nmodel_reasoning_effort = ' + json.dumps(effort)
            + '\n' + permissions_config())
    if runtime:
        text += ('\n[mcp_servers.deploom]\ncommand = ' + json.dumps(runtime['mcpCommand'][0])
                 + '\nargs = ' + json.dumps(runtime['mcpCommand'][1:]) + '\n')
        text += '\n[mcp_servers.deploom.env]\n'
        text += ''.join(key + ' = ' + json.dumps(value) + '\n' for key, value in sorted(mcp_environment(runtime).items()))
    return text


def runtime_readiness(docker, root, runtime, *, diagnostic=None):
    request = {'binding': runtime['runtimeBinding'], 'pythonExecutable': runtime['pythonExecutable'],
               'helperExecutable': runtime['helperExecutable'], 'transitions': [
        {'package': task['package'], 'from_version': task['from'], 'to_version': task['to'], 'package_manager': 'npm'}
        for task in trials.MANIFEST['tasks']]}
    row, stdout, stderr = docker.execute([runtime['pythonExecutable'], '-I', '-B', '/readiness.py'],
                                         mounts=[(root, '/deploom', True), (HERE / 'runtime_readiness.py', '/readiness.py', True)],
                                         environment=mcp_environment(runtime), inputs=canonical(request), timeout=60)
    if row['exitCode'] != 0 or row.get('refusal') or row['cleanup']['status'] != 'PASS':
        if diagnostic is not None:
            # This probe mounts only the public sealed artifacts.
            write_new(diagnostic, {'status': 'FAIL', 'phase': 'installed-reader', 'modelCalls': 0,
                                   'container': row, 'stderr': stderr[-4096:].decode('utf-8', 'replace')})
        raise ValueError('Installed offline MCP runtime readiness failed')
    result = json.loads(stdout)
    if (result.get('status') != 'PASS_INSTALLED_OFFLINE_MCP' or result.get('modelCalls') != 0
            or result.get('indexSha256') != runtime['runtimeBinding']['knowledgeIndexSha256']
            or result.get('runtimeReadonly') is not True
            or result.get('queriesFound') != len(request['transitions'])):
        raise ValueError('Offline readiness receipt does not bind the registered index and queries')
    helper, _, stderr = docker.execute([runtime['helperExecutable'], '--help'], mounts=[(root, '/deploom', True)],
                                       environment=mcp_environment(runtime), timeout=30)
    if helper['exitCode'] or helper.get('refusal'):
        if diagnostic is not None:
            write_new(diagnostic, {'status': 'FAIL', 'phase': 'workspace-helper', 'modelCalls': 0,
                                   'container': helper, 'stderr': stderr[-4096:].decode('utf-8', 'replace')})
        raise ValueError('Installed Skill workspace helper is not runnable')
    discovery = skill_discovery(docker, root / runtime['skillDirectory'])
    return {**result, 'container': row, 'helper': helper, 'skillDiscovery': discovery}


def skill_discovery(docker, skill=None):
    mounts = [(HERE / 'skill_discovery.cjs', '/skill-discovery.cjs', True)]
    if skill is not None:
        mounts.append((skill, SKILL_TARGET, True))
    row, stdout, _ = docker.execute([BINARIES['node'], '/skill-discovery.cjs', 'present' if skill else 'absent'],
                                    mounts=mounts, timeout=30)
    if row['exitCode'] or row.get('refusal'):
        raise ValueError('Pinned Codex did not discover the intended Skill arm through skills/list')
    result = json.loads(stdout)
    if result.get('status') != 'PASS_SKILL_DISCOVERY_NO_MODEL' or result.get('present') != bool(skill):
        raise ValueError('Skill discovery receipt differs from the intended arm')
    return {**result, 'container': row}


def native_mount_scope(docker, output, workspace, cache, mounts):
    markers = {workspace: b'workspace', cache: b'cache',
               workspace / '.git': b'git', workspace / '.agents': b'agents'}
    for directory, data in markers.items():
        (directory / 'mount-scope-control').write_bytes(data)
    common = [BUNDLED_BWRAP, '--new-session', '--die-with-parent', '--ro-bind', '/', '/',
              '--dev', '/dev', '--unshare-user', '--unshare-pid', '--unshare-ipc', '--unshare-net',
              '--bind', '/workspace', '/workspace', '--bind', '/cache', '/cache', '--cap-drop', 'ALL']
    check = ("const fs=require('node:fs');const markers={'/workspace':'workspace','/cache':'cache',"
             "'/workspace/.git':'git','/workspace/.agents':'agents'};"
             "for(const [dir,bytes] of Object.entries(markers))"
             "if(fs.readFileSync(dir+'/mount-scope-control','utf8')!==bytes)throw Error('wrong bind');"
             "console.log('MOUNT_PAIRS_UNCHANGED');")
    results = {}
    for name, flag, source, target in (
            ('same-path', '--ro-bind', '/workspace/.git', '/workspace/.git'),
            ('root-alias', '--bind', '/workspace', '/cache'),
            ('metadata-alias', '--ro-bind', '/workspace/.git', '/workspace/.agents')):
        row, stdout, stderr = docker.execute(
            [*common, flag, source, target, '--', BINARIES['node'], '-e', check],
            mounts=mounts, native_sandbox=True, timeout=30)
        write_new(output / ('mount-scope-' + name + '.json'), row)
        (output / ('mount-scope-' + name + '.stderr')).write_bytes(stderr)
        if row.get('refusal') or row['cleanup']['status'] != 'PASS':
            raise ValueError('Native mount scope cleanup or execution is unproven')
        if name == 'same-path':
            if row['exitCode'] != 0 or stdout.strip() != b'MOUNT_PAIRS_UNCHANGED':
                raise ValueError('The bundled bubblewrap did not complete the matching bind control')
        else:
            refusal = (f"bwrap: Can't bind mount /oldroot{source} on /newroot{target}: "
                       "Unable to mount source on destination: Permission denied").encode()
            if row['exitCode'] != 1 or stdout.strip() or refusal not in stderr.splitlines():
                raise ValueError('The reviewed AppArmor policy did not prove denial of ' + name)
        results[name] = row
    if any((directory / 'mount-scope-control').read_bytes() != data for directory, data in markers.items()):
        raise ValueError('A mount scope canary changed')
    return results


def production_cli_readiness(docker, output):
    """Use the real CLI's sandbox command; no prompt, auth or model is involved."""
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    for name, args in [('execHelp', ['exec', '--help']), ('sandboxHelp', ['sandbox', '--help'])]:
        row, stdout, stderr = docker.execute([BINARIES['codex'], *args], timeout=30)
        (output / (name + '.stdout')).write_bytes(stdout)
        (output / (name + '.stderr')).write_bytes(stderr)
        if row['exitCode'] != 0 or row.get('refusal') or b'Usage:' not in stdout:
            raise ValueError('Pinned production CLI help failed: ' + name)
        results[name] = row
    workspace, cache, denied = (output / name for name in ('workspace', 'cache', 'outside'))
    for path in (workspace, cache, denied):
        path.mkdir()
    settings = output / 'permissions.toml'
    settings.write_text(permissions_config(), encoding='utf-8')
    results['permissionProfile'] = {'name': PERMISSION_PROFILE, 'configSha256': digest(settings),
                                    'extends': ':workspace', 'workspaceRoots': ['/workspace', '/cache'],
                                    'networkEnabled': False, 'managedRequirementsIncluded': True,
                                    'execSelection': 'default_permissions', 'legacySandboxOverride': False}
    write_new(output / 'permission-profile.json', results['permissionProfile'])
    # The inert fixture exercises the exact paid credential mount shape.
    auth_fixture = output / 'synthetic-auth-canary.fixture'
    auth_fixture.write_bytes(SYNTHETIC_AUTH)
    auth_fixture.chmod(0o600)
    mounts = [(workspace, '/workspace', False), (cache, '/cache', False), (denied, '/inner-denied', False),
              (settings, '/codex/config.toml', True), (auth_fixture, '/codex/auth.json', True)]
    # Prove the same mounts were writable before invoking the native sandbox.
    protected = ('.git', '.agents', '.codex', '.aws')
    for name in protected:
        (workspace / name).mkdir()
    control_files = [denied / 'outer-control', *(workspace / name / 'outer-control' for name in protected)]
    control_paths = ['/inner-denied/outer-control', *('/workspace/' + name + '/outer-control' for name in protected)]
    setup = "const fs=require('node:fs');const controls=" + json.dumps(control_paths) + ";"
    absent = json.dumps(['/cache/' + name for name in protected])
    outer = (setup + "if(fs.readFileSync('/proc/self/attr/current','utf8').trim()!=="
             + json.dumps(NATIVE_APPARMOR + ' (enforce)') + ")throw Error('AppArmor profile is not enforcing');"
             "if(JSON.parse(fs.readFileSync('/codex/auth.json','utf8')).OPENAI_API_KEY!=='PUBLIC_AUTH_CANARY')"
             "throw Error('auth canary unreadable outside');"
             "for(const path of controls)fs.writeFileSync(path,'allowed');")
    row, _, _ = docker.execute([BINARIES['node'], '-e', outer], mounts=mounts, native_sandbox=True)
    write_new(output / 'native-sandbox-outer.json', row)
    if (row['exitCode'] or row.get('refusal')
            or any(not path.is_file() or path.read_bytes() != b'allowed' for path in control_files)):
        raise ValueError('Native sandbox outer control failed')
    login, _, stderr = docker.execute([BINARIES['codex'], 'login', 'status'], mounts=mounts,
                                       native_sandbox=True, timeout=30)
    write_new(output / 'synthetic-auth-status.json', login)
    if login['exitCode'] or login.get('refusal') or b'API key configured' not in stderr:
        raise ValueError('Pinned Codex did not locally recognize the synthetic credential format')
    results['syntheticAuthOuterStatus'] = login
    program = (setup + "fs.writeFileSync('/workspace/native-ok','ok');"
               "fs.writeFileSync('/cache/native-ok','ok');"
               "function mustRefuse(path){try{fs.writeFileSync(path,'bad');return false;}"
               "catch(e){if(!['EACCES','EPERM','EROFS'].includes(e.code))throw e;return true;}}"
               "const refused=controls.map(path=>{"
               "if(fs.readFileSync(path,'utf8')!=='allowed')throw Error('control unreadable');"
               "const overwrite=mustRefuse(path);"
               "return mustRefuse(path.replace(/outer-control$/,'native-must-refuse'))&&overwrite;});"
               "const missing=" + absent + ".map(dir=>fs.statSync(dir).isDirectory()&&mustRefuse(dir+'/native-must-refuse'));"
               "let authReadRefused=false;try{fs.readFileSync('/codex/auth.json')}catch(e){"
               "if(!['EACCES','EPERM'].includes(e.code))throw e;authReadRefused=true;}"
               "console.log(JSON.stringify({workspaceWrite:true,cacheWrite:true,outsideWriteRefused:refused[0],"
               "protectedWritesRefused:refused.slice(1),missingProtectedWritesRefused:missing,authReadRefused}));"
               "if(refused.includes(false)||missing.includes(false)||!authReadRefused)process.exit(1);")
    command = [BINARIES['codex'], 'sandbox', '--permission-profile', PERMISSION_PROFILE, '--include-managed-config',
               '--cd', '/workspace', '--', BINARIES['node'], '-e', program]
    row, stdout, stderr = docker.execute(command, mounts=mounts, timeout=30, native_sandbox=True)
    (output / 'native-sandbox.stdout').write_bytes(stdout)
    (output / 'native-sandbox.stderr').write_bytes(stderr)
    write_new(output / 'native-sandbox.json', row)
    if (row['exitCode'] != 0 or row.get('refusal') or not (workspace / 'native-ok').is_file()
            or not (cache / 'native-ok').is_file()
            or any(not path.is_file() or path.read_bytes() != b'allowed'
                   or path.with_name('native-must-refuse').exists() for path in control_files)
            or any((cache / name).exists() for name in protected)
            or auth_fixture.read_bytes() != SYNTHETIC_AUTH):
        raise ValueError('Native Codex workspace sandbox is unavailable or did not enforce its boundary; it will not be disabled')
    observed = json.loads(stdout)
    if observed != {'workspaceWrite': True, 'cacheWrite': True, 'outsideWriteRefused': True,
                    'protectedWritesRefused': [True] * len(protected),
                    'missingProtectedWritesRefused': [True] * len(protected), 'authReadRefused': True}:
        raise ValueError('Incomplete native sandbox observations')
    results['nativeSandbox'] = {**row, 'protectedPathsPreserved': list(protected), 'syntheticAuthReadRefused': True}
    results['nativeMountScope'] = native_mount_scope(docker, output, workspace, cache, mounts)
    results['baselineSkillDiscovery'] = skill_discovery(docker)
    skill = output / 'discovery-fixture'
    skill.mkdir()
    (skill / 'SKILL.md').write_text('---\nname: deploom-upgrade\ndescription: No-model discovery boundary fixture.\n---\nFixture only; never used for a paid task.\n')
    results['enabledSkillDiscovery'] = skill_discovery(docker, skill)
    return {'status': 'PASS_NATIVE_CLI_NO_MODEL', 'modelCalls': 0, 'modelApiRequests': 0, 'checks': results}


def block(ledger_dir, identifier, reason):
    with usage.locked(ledger_dir) as ledger:
        ledger['admissionBlocked'] = True
        row = ledger['attempts'][identifier]
        row['executionFailure'] = reason
        if row.get('status') == 'PASS':
            row['status'] = 'FAIL'


def grade_in_containers(docker, project, task, cache):
    cleanups = []
    def execute(argv, cwd, environment, **kwargs):
        translated = [str(value).replace(str(HERE / 'oracle.cjs'), '/oracle.cjs').replace(str(project), '/workspace') for value in argv]
        mounts = [(project, '/workspace', False), (cache, '/cache', False), (HERE / 'oracle.cjs', '/oracle.cjs', True)]
        try:
            result = docker.execute(translated, mounts=mounts, inputs=kwargs.get('input_bytes') or b'',
                                    timeout=kwargs.get('timeout', 120), environment={'FORCE_COLOR': environment.get('FORCE_COLOR', '0')},
                                    output_limit=trials.MAX_OUTPUT)
        except BaseException:
            cleanups.append(False)
            raise
        cleanups.append(result[0].get('cleanup', {}).get('status') == 'PASS')
        return result
    result = trials.grade(project, task, cache, command_runner=execute,
                          qualified_tools=(BINARIES['node'], BINARIES['npm'], {key: trials.MANIFEST['toolchain'][key] for key in ('node', 'npm')}))
    result['executionBoundary'] = 'Fresh network-none Docker containers; expected observations stay in the host parent'
    result['containerCleanupVerified'] = all(cleanups)
    return result


def attempt(prepared, ledger_dir, identifier, output, *, paid=False, auth_file=None, synthetic=False, synthetic_action='repair'):
    if paid == synthetic:
        raise ValueError('Explicitly choose paid execution or the synthetic no-model probe')
    if not paid and auth_file is not None:
        raise ValueError('The no-model probe must never receive authentication')
    ledger = read_json(ledger_dir / 'ledger.json')
    registered = read_json(ledger_dir / 'executor-registration.json')
    if registered['synthetic'] != synthetic or registered['planSha256'] != ledger['planSha256'] or registered['ledgerConfigurationSha256'] != ledger['configurationSha256']:
        raise ValueError('Execution registration differs from the ledger')
    plan_path = prepared / 'plan.json'
    plan = read_json(plan_path)
    if digest(plan_path) != ledger['planSha256']:
        raise ValueError('Prepared assignment plan changed')
    order = [row['id'] for row in plan['assignments'] if row['id'] not in ledger['attempts']]
    if not order or identifier != order[0]:
        raise ValueError('Preserve the registered AB/BA assignment order')
    assigned = ledger['assignments'].get(identifier)
    if not assigned or assigned['task'] not in trials.TASKS:
        raise ValueError('Unknown task')
    task = trials.TASKS[assigned['task']]
    seed = prepared / 'workspaces' / identifier
    if trials.inventory(seed) != assigned['source'] or usage.digest(trials.prompt(task).encode()) != assigned['promptSha256']:
        raise ValueError('Prepared task or prompt changed')
    config = registered['configuration']
    runtime_root, runtime = verify_runtime(config, ledger['configuration']['runtimeBinding'])
    docker = Docker(config)
    if docker.inspect_image(synthetic) != registered['image'] or docker.toolchain() != registered['toolchain']:
        raise ValueError('Container runtime changed after qualification')
    if paid:
        qualified = registered.get('clientReadiness', {}).get('checks', {})
        native = qualified.get('nativeSandbox', {})
        current_policy = native_policy_identity(read_json(regular(NATIVE_POLICY / 'seccomp.json')))
        if (native.get('syntheticAuthReadRefused') is not True
                or qualified.get('permissionProfile', {}).get('configSha256') != usage.digest(permissions_config().encode())
                or any(native.get('isolation', {}).get(key) != value for key, value in current_policy.items())):
            raise ValueError('Nested sandbox policy differs from the qualified registration')
        runtime_readiness(docker, runtime_root, runtime)
        if auth_file is None:
            raise ValueError('An operator-provided dedicated auth.json is required for a real run')
        auth_file = dedicated_auth_file(auth_file, prepared, runtime_root)
    output = output.absolute()
    for protected in (prepared.absolute(), ledger_dir.absolute(), HERE, runtime_root):
        if output.is_relative_to(protected) or protected.is_relative_to(output):
            raise ValueError('Execution output must be separate from trusted inputs and the ledger')
    output.mkdir(parents=True, exist_ok=False)
    os.chmod(output, 0o700)
    project, agent_cache, evaluator_cache = output / 'workspace', output / 'agent-cache', output / 'evaluator-cache'
    # Independent byte copies, never links or a shared writable cache between arms.
    inventory(seed)
    source_cache = prepared / 'package-cache' / assigned['task']
    inventory(source_cache)
    shutil.copytree(seed, project)
    shutil.copytree(source_cache, agent_cache)
    shutil.copytree(source_cache, evaluator_cache)
    enabled = assigned['arm'] == 'with-deploom'
    settings = output / 'config.toml'
    settings.write_text(container_config(ledger['model'], config['reasoningEffort'], runtime if enabled else None), encoding='utf-8')
    mounts = [(project, '/workspace', False), (agent_cache, '/cache', False), (settings, '/codex/config.toml', True)]
    if enabled:
        mounts.extend([(runtime_root, '/deploom', True), (runtime_root / runtime['skillDirectory'], SKILL_TARGET, True)])
    if auth_file:
        mounts.append((auth_file, '/codex/auth.json', True))
    argv = exec_command()
    if synthetic:
        argv = [BINARIES['codex'], '--synthetic-action', synthetic_action, '--task', assigned['task']]
    usage.reserve(ledger_dir, identifier)
    events_path, grade_path = output / 'native-events.jsonl', output / 'grade.json'
    events_path.write_bytes(b'')
    started = time.monotonic()
    failure = None
    try:
        row, events, errors = docker.execute(argv, mounts=mounts, inputs=trials.prompt(task).encode(),
                                             network='bridge' if paid else 'none',
                                             environment=mcp_environment(runtime) if enabled else None,
                                             timeout=ledger['configuration']['limits']['wallSeconds'], native_sandbox=paid)
        events_path.write_bytes(events)
        # Raw stderr stays private; compact receipts retain its hash, not its contents.
        (output / 'native-stderr.txt').write_bytes(errors)
        write_new(output / 'execution.json', row)
        if row['exitCode'] != 0 or row.get('refusal') or row['cleanup']['status'] != 'PASS':
            failure = row.get('refusal', 'CLIENT_FAILED')
        grade = (grade_in_containers(docker, project, task, evaluator_cache) if not failure else
                 {'schema': 1, 'task': task['id'], 'modelCalls': 0, 'status': 'FAIL', 'reason': failure})
        if grade.get('containerCleanupVerified') is False:
            failure = 'GRADER_CLEANUP_UNPROVEN'
            grade['status'] = 'FAIL'
        write_new(grade_path, grade)
        elapsed = row['seconds']
        result = usage.record(ledger_dir, identifier, events_path, grade_path, elapsed)
        if failure:
            block(ledger_dir, identifier, failure)
        write_new(output / 'result.json', {**result, 'synthetic': synthetic, 'modelExecutionRequested': paid,
                                          'elapsedIncludingGradeSeconds': round(time.monotonic() - started, 3)})
        return result
    except BaseException as error:
        # An interrupted external request can have unknown cost. Retain the
        # reservation and refuse another run; never invent zero-cost telemetry.
        block(ledger_dir, identifier, type(error).__name__)
        write_new(output / 'interrupted.json', {'status': 'UNKNOWN', 'reason': type(error).__name__,
                                               'synthetic': synthetic, 'reservationRetained': True})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    seal = commands.add_parser('seal-runtime')
    seal.add_argument('--root', type=Path, required=True)
    seal.add_argument('--metadata', type=Path, required=True)
    materialize = commands.add_parser('materialize-runtime')
    materialize.add_argument('--source', type=Path, required=True)
    materialize.add_argument('--out', type=Path, required=True)
    materialize.add_argument('--receipt', type=Path, required=True)
    check = commands.add_parser('check-runtime')
    check.add_argument('--config', type=Path, required=True)
    check.add_argument('--out', type=Path, required=True)
    register = commands.add_parser('register')
    register.add_argument('--ledger', type=Path, required=True)
    register.add_argument('--config', type=Path, required=True)
    register.add_argument('--synthetic', action='store_true')
    run = commands.add_parser('run')
    run.add_argument('--prepared', type=Path, required=True)
    run.add_argument('--ledger', type=Path, required=True)
    run.add_argument('--id', required=True)
    run.add_argument('--out', type=Path, required=True)
    run.add_argument('--execute-paid-run', action='store_true')
    run.add_argument('--auth-file', type=Path)
    args = parser.parse_args()
    if args.command == 'seal-runtime':
        result = seal_runtime(args.root, args.metadata)
    elif args.command == 'materialize-runtime':
        result = materialize_runtime(args.source, args.out, args.receipt)
    elif args.command == 'check-runtime':
        config = read_json(args.config)
        metadata = read_json(Path(config['runtimeRoot']) / RUNTIME_MANIFEST)
        root, runtime = verify_runtime(config, metadata['runtimeBinding'])
        docker = Docker(config)
        result = {'schema': 1, 'status': 'PASS_RUNTIME_NO_MODEL', 'modelCalls': 0,
                  'image': docker.inspect_image(False), 'toolchain': docker.toolchain(),
                  'runtime': runtime_readiness(docker, root, runtime, diagnostic=args.out.with_suffix('.diagnostics.json'))}
        write_new(args.out, result)
    elif args.command == 'register':
        result = registration(args.ledger, args.config, synthetic=args.synthetic)
    else:
        result = attempt(args.prepared, args.ledger, args.id, args.out, paid=args.execute_paid_run, auth_file=args.auth_file)
    print(json.dumps({key: value for key, value in result.items() if key in ('status', 'synthetic', 'modelCalls', 'runtimeManifestSha256', 'files')}))


if __name__ == '__main__':
    main()
