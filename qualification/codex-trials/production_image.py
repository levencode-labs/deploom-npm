"""Build and qualify pinned Codex 0.166.0 without auth or model execution."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import platform
import shutil
import tarfile
from urllib.request import urlopen

import docker_runner as runner
import image_builder

INPUTS = runner.HERE / 'codex-client-inputs.json'


def retained_archive(cache, spec):
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / (spec['id'] + '.tgz')
    if not path.exists():
        with urlopen(spec['url'], timeout=60) as response, path.open('xb') as output:
            if response.geturl() != spec['url']:
                raise ValueError('Unexpected public archive redirect')
            remaining = spec['bytes']
            while remaining:
                chunk = response.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise ValueError('Truncated pinned Codex archive')
                output.write(chunk)
                remaining -= len(chunk)
            if response.read(1):
                raise ValueError('Codex archive exceeds its retained byte count')
    if path.stat().st_size != spec['bytes'] or runner.digest(path) != spec['sha256']:
        raise ValueError('Pinned Codex archive byte identity differs')
    with path.open('rb') as stream:
        integrity = 'sha512-' + base64.b64encode(hashlib.file_digest(stream, 'sha512').digest()).decode('ascii')
    if integrity != spec['integrity']:
        raise ValueError('Pinned npm SRI differs')
    return path


def extract(archive, destination, spec):
    destination.mkdir(parents=True, exist_ok=False)
    with tarfile.open(archive, mode='r:gz') as package:
        members = package.getmembers()
        names = [member.name for member in members]
        if (len(names) != spec['files'] or len(set(names)) != len(names)
                or sum(member.size for member in members) != spec['unpackedBytes']):
            raise ValueError('Codex archive inventory differs')
        for member in members:
            path = PurePosixPath(member.name)
            if not member.isfile() or path.parts[0] != 'package' or len(path.parts) < 2:
                raise ValueError('Unexpected Codex archive member type')
            relative = runner.relative('/'.join(path.parts[1:]))
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with package.extractfile(member) as source, target.open('xb') as output:
                shutil.copyfileobj(source, output)
            target.chmod(0o755 if member.mode & 0o111 else 0o644)
    identity = runner.read_json(destination / 'package.json')
    if (identity['name'], identity['version']) != (spec['name'], spec['version']):
        raise ValueError('Installed public Codex package identity differs')


def build(output, cache):
    if platform.machine().lower() not in ('x86_64', 'amd64'):
        raise ValueError('This pinned production recipe qualifies Linux x64 only')
    output = output.absolute()
    output.mkdir(parents=True, exist_ok=False)
    report = {'schema': 1, 'status': 'RUNNING', 'modelCalls': 0, 'modelApiRequests': 0,
              'inputsSha256': runner.digest(INPUTS), 'scope': 'Public CLI installation and native sandbox capability, no model acceptance'}
    try:
        pins = runner.read_json(INPUTS)['packages']
        context, root = image_builder.stage_base(output)
        # Portable Python needs two glibc libraries outside Node/Git's closure.
        glibc = Path('/lib/x86_64-linux-gnu')
        for library in ('libutil.so.1', 'librt.so.1'):
            path = glibc / library
            image_builder.copy_binary(root, path, str(path))
        package_root = root / 'usr/local/lib/node_modules/@openai/codex'
        for spec, destination in zip(pins, (package_root, package_root / 'node_modules/@openai/codex-linux-x64')):
            extract(retained_archive(cache, spec), destination, spec)
        package = runner.read_json(package_root / 'package.json')
        if package['optionalDependencies']['@openai/codex-linux-x64'] != 'npm:@openai/codex@' + pins[1]['version']:
            raise ValueError('Codex wrapper does not bind the retained platform package')
        # A fixed launcher preserves the shipped ESM entrypoint and resource
        # discovery. It never uses npm install, lifecycle scripts or @latest.
        launcher = root / 'usr/local/bin/codex'
        launcher.write_text('#!/bin/sh\nexec /usr/local/bin/node /usr/local/lib/node_modules/@openai/codex/bin/codex.js "$@"\n')
        launcher.chmod(0o755)
        rg = package_root / 'node_modules/@openai/codex-linux-x64/vendor/x86_64-unknown-linux-musl/codex-path/rg'
        shutil.copy2(rg, root / 'usr/local/bin/rg')
        files = runner.inventory(root)
        runner.write_new(output / 'image-files.json', files)
        report['rootfsFilesSha256'] = runner.usage.digest(runner.canonical(files))
        image = image_builder.finish(context, output, 'production')
        docker = runner.Docker({'image': image})
        report['image'] = docker.inspect_image(False)
        report['toolchain'] = docker.toolchain()
        report['clientReadiness'] = runner.production_cli_readiness(docker, output / 'sandbox-probe')
        report['status'] = 'PASS_PRODUCTION_CLI_NO_MODEL'
    except BaseException as error:
        report['status'] = 'FAIL'
        report['reason'] = str(error)
        raise
    finally:
        runner.write_new(output / 'production-image.json', report)
        print(json.dumps({key: report[key] for key in ('status', 'modelCalls', 'modelApiRequests')}))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--archive-cache', type=Path, required=True)
    arguments = parser.parse_args()
    build(arguments.out, arguments.archive_cache)
