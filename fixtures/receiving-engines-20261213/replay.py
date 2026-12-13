"""Rebuild the four frozen work-cohort engine observations from immutable upstream Git objects."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from semantic_version import NpmSpec, Version
import yaml

FIXTURE = Path(__file__).resolve().parent
STUDY = FIXTURE.parents[1] / 'knowledge/review/receiving-20261213'
sys.path.insert(0, str(STUDY))
from extract_training import read_pnpm, resolve

CASES = {
    'train-b29fde3deda7d7a0': ('eslint', '18.12.0', '18.18.0'),
    'train-17caa076b977a9b6': ('eslint', '20.8.1', '20.9.0'),
    'train-53bdd9f2efe59145': ('eslint', '22.12.0', '22.13.0'),
    'train-9b4dd8c959709cc5': ('@babel/core', '22.15.0', '22.18.0'),
}
RELEASES = {
    'eslint': ('eslint/eslint', 'eslint.git', 'package.json', {
        '8.57.0': 'abea3b6f399fde9e28cf6dc5d6c013938f163cdc',
        '8.57.1': '5b9414c501c58bfa85f41f96f821973c41e8ae74',
        '9.28.0': 'f341f21e024388e602cfccee06e11b9113a2d298',
        '9.32.0': '2364031090daafe34e80904c32065bfe4692d7a2',
        '10.0.2': '55122d6f971119607c85b0df8e62942171c939f7',
    }),
    '@babel/core': ('babel/babel', 'babel.git', 'packages/babel-core/package.json', {
        '7.29.6': '04ea6b27fdac8f40c3481aec2080ac9678779509',
        '8.0.6': '9e408d6bf09af067165d303165f9537b4cac1268',
    }),
}


def require(value, reason):
    if not value:
        raise ValueError(reason)


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], timeout=30)


def snapshot(cache, row, package, arm, version):
    repo = cache / 'engine-study.git'
    manifest_raw = git(repo, 'show', f"{row[arm]}:{row['manifest']}")
    lock_raw = git(repo, 'show', f"{row[arm]}:{row['lock']}")
    require(sha256(manifest_raw).hexdigest() == row['sha256'][arm + 'Manifest']
            and sha256(lock_raw).hexdigest() == row['sha256'][arm + 'Lock'], 'receiver input SHA mismatch')
    manifest = json.loads(manifest_raw)
    if row['profile'] == 'npm':
        packages = json.loads(lock_raw)['packages']
        direct = packages['node_modules/' + package]
        index = packages
        integrity = direct['integrity']
    else:
        lock = yaml.safe_load(lock_raw)
        direct = lock['packages'][f'{package}@{version}']
        index = read_pnpm(lock_raw.decode())
        integrity = direct['resolution']['integrity']
    require(resolve(row['profile'], manifest, index, row['manifest'])[package] == version,
            'different owning lock version')
    source_repo, clone, path, commits = RELEASES[package]
    commit = commits[version]
    release_raw = git(cache / clone, 'show', f'{commit}:{path}')
    release = json.loads(release_raw)
    require((release['name'], release['version']) == (package, version), 'wrong release identity')
    require(release['engines']['node'] == direct['engines']['node'], 'upstream and receiver engine differ')
    lock_receipt = dict(version=version, node=direct['engines']['node'], integrity=integrity)
    if package == '@babel/core':
        preset = packages['node_modules/@babel/preset-env']
        lock_receipt['preset'] = dict(version=preset['version'], corePeer=preset['peerDependencies'][package])
    return dict(commit=row[arm], lock=lock_receipt,
                release=dict(project=source_repo, commit=commit, path=path, sha256=sha256(release_raw).hexdigest(),
                             package=package, version=version, node=release['engines']['node']))


def capture(cache):
    frozen = (STUDY / 'training.jsonl').read_bytes()
    require(sha256(frozen).hexdigest() == '037131002e3dc6b6bf1ac1d308257675c7922a386b2b905dc2826cffe8dc15bb',
            'working cohort changed')
    rows = {r['id']: r for r in map(json.loads, frozen.splitlines()) if r['id'] in CASES}
    observations = []
    for key, (package, reject, accept) in CASES.items():
        row = rows[key]
        require(git(cache / 'engine-study.git', 'rev-parse', row['head'] + '^').decode().strip() == row['base'],
                'receiver first parent changed')
        before, after = row['changes'][package]
        base = snapshot(cache, row, package, 'base', before)
        target = snapshot(cache, row, package, 'head', after)
        old = NpmSpec(base['release']['node'])
        new = NpmSpec(target['release']['node'])
        require(old.match(Version(reject)) and not new.match(Version(reject)) and new.match(Version(accept)),
                'engine boundary control failed')
        if package == '@babel/core':
            held = NpmSpec(base['lock']['preset']['corePeer'])
            selected = NpmSpec(target['lock']['preset']['corePeer'])
            require(held.match(Version(before)) and not held.match(Version(after)) and selected.match(Version(after)),
                    'preset peer boundary control failed')
        observations.append({'case': key, 'project': row['project'], 'profile': row['profile'],
                             'baseManagerVersion': row['baseManagerVersion'], 'targetManagerVersion': row['managerVersion'],
                             'package': package, 'from': before, 'to': after,
                             'base': base, 'target': target, 'oldOnlyNode': reject, 'acceptedTargetNode': accept})
    return {'trainingSha256': sha256(frozen).hexdigest(), 'observations': observations}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bare_repo_root', type=Path)
    parser.add_argument('--capture', type=Path, help='Write a draft receipt to a new file')
    args = parser.parse_args()
    data = capture(args.bare_repo_root)
    if args.capture:
        with args.capture.open('x', encoding='utf-8', newline='\n') as output:
            output.write(json.dumps(data, indent=2) + '\n')
    else:
        require(data == json.loads((FIXTURE / 'observations.json').read_bytes()), 'recorded observations changed')
    print(f"Verified {len(data['observations'])} first-parent source/lock transitions.")
