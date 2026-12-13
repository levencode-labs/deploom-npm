"""Read-only receipt extraction from exact upstream git objects. Never executes project code.

python3 extract_holdout.py --verify holdout.jsonl
Requires Python 3.12, PyYAML 6.0.3 and git. Populates receivers/ with exact files.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import yaml


def digest(data):
    return hashlib.sha256(data).hexdigest()


def ver(s):
    if isinstance(s, str) and re.fullmatch(r'(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}', s):
        return tuple(map(int, s.split('.')))


def obj(data):
    return yaml.load(data, Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader)) or {}


def yarn_versions(data, names, classic):
    entries = {}
    pattern = (r'^([^\s#].*):\n  version "([^"\n]+)"' if classic
               else r'^"([^\n]+)":\n  version: "?([^"\n]+)"?\n  resolution: "([^\n]+)"')
    for m in re.finditer(pattern, data, re.M):
        for key in m[1].split(', '):
            desc = key.strip('"')
            entries.setdefault(desc, set()).add((m[2], None if classic else m[3]))
    out = {}
    for name, spec in names.items():
        if not isinstance(spec, str) or ':' in spec:
            continue
        ident = name + ('@' if classic else '@npm:') + spec
        vals = entries.get(ident, set())
        if len(vals) != 1:
            continue
        v, source = next(iter(vals))
        if source is None or source == name + '@npm:' + v:
            out[name] = v
    return out


LOCKS = ('package-lock.json', 'pnpm-lock.yaml', 'yarn.lock')
FIELDS = ('dependencies', 'devDependencies', 'optionalDependencies')
PROFILES = ('npm', 'pnpm', 'yarn-classic', 'yarn-berry', 'yarn-pnp')


def state(files, lock):
    manifest = json.loads(files['package.json'])
    names = {k: v for section in FIELDS for k, v in manifest.get(section, {}).items() if isinstance(v, str)}
    pm = manifest.get('packageManager', '')
    data = files[lock].decode()
    if lock == 'package-lock.json':
        profile = 'npm'
        packages = json.loads(data)['packages']
        versions = {}
        for name, spec in names.items():
            meta = packages.get('node_modules/' + name, {})
            if (not meta.get('link') and meta.get('name', name) == name and ':' not in spec
                    and any(packages[''].get(field, {}).get(name) == spec for field in FIELDS)):
                versions[name] = meta.get('version')
    elif lock == 'pnpm-lock.yaml':
        profile = 'pnpm'
        last = data.split('\n---\n')[-1]
        root = obj(last.split('\npackages:\n')[0])['importers']['.']
        versions = {}
        packages = {line.strip()[:-1].strip("'\"") for line in last.splitlines()
                    if line.startswith("  ") and not line.startswith("   ") and line.endswith(":")}
        for section in FIELDS:
            for name, record in root.get(section, {}).items():
                if name not in names or not isinstance(record, dict) or record.get('specifier') != names[name]:
                    continue
                v = str(record.get('version', '')).split('(')[0]
                if ver(v) and name + "@" + v in packages:
                    versions[name] = v
    else:
        classic = '# yarn lockfile v1' in data[:256]
        if classic:
            profile = 'yarn-classic'
        else:
            if '__metadata:' not in data[:300]:
                return
            mode = obj(files.get('.yarnrc.yml', b'' )).get('nodeLinker')
            profile = {'pnp': 'yarn-pnp', 'node-modules': 'yarn-berry'}.get(mode)
            if not profile:
                return
        versions = yarn_versions(data, names, classic)
    if pm and not pm.startswith(profile.split('-')[0] + '@'):
        return
    manager = pm.split('@', 1)[1].split('+')[0] if pm else None
    if manager and (not ver(manager) or profile.startswith('yarn') and (ver(manager)[0] == 1) != (profile == 'yarn-classic')):
        return
    return profile, manager, manifest.get('engines', {}).get('node'), names, {k: v for k, v in versions.items() if ver(v)}


class Upstream:
    def __init__(self, project):
        if not re.fullmatch(r'[\w.-]+/[\w.-]+', project):
            raise ValueError(project)
        self.project = project
        self.path = Path('repos') / project.replace('/', '_')
        self.git = ['git', '-C', str(self.path)]

    def fetch(self, heads):
        if not self.path.exists():
            self.path.mkdir(parents=True)
            subprocess.run(self.git + ['init','--quiet'], check=True)
        missing = [h for h in heads if subprocess.run(self.git + ['cat-file','-e', h+'^1'], stderr=subprocess.DEVNULL).returncode]
        if missing:
            subprocess.run(self.git + ['fetch', '--depth=2', '--no-tags', 'https://github.com/'+self.project+'.git', *missing], check=True)

    def __enter__(self):
        self.proc = subprocess.Popen(self.git + ['cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        return self

    def __exit__(self, *args):
        self.proc.stdin.close()
        self.proc.stdout.close()
        self.proc.wait()

    def read(self, rev, name):
        self.proc.stdin.write(f'{rev}:{name}\n'.encode())
        self.proc.stdin.flush()
        result = self.proc.stdout.readline().split()
        if result[-1] == b'missing':
            return None
        data = self.proc.stdout.read(int(result[2]))
        assert self.proc.stdout.read(1) == b'\n'
        return data

    def files(self, rev, lock):
        files = {}
        for name in ['package.json', lock, *(['.yarnrc.yml'] if lock == 'yarn.lock' else ['pnpm-workspace.yaml'] if lock == 'pnpm-lock.yaml' else [])]:
            b = self.read(rev, name)
            if b is not None:
                files[name] = b
        return files

    def extract(self, head, base, lock, save=False):
        a, b = [self.files(rev, lock) for rev in (base, head)]
        if a.get(lock) == b.get(lock):
            return
        before, after = [state(files, lock) for files in (a, b)]
        if not before or not after or before[0] != after[0]:
            return
        profile, manager, node, declarations, old = before
        target = after[-1]
        changed = {k:[v, target[k]] for k, v in sorted(old.items()) if k in target and v != target[k]}
        if not changed or any(ver(x) >= ver(y) for x,y in changed.values()):
            return
        retained = {k:v for k, v in sorted(old.items()) if target.get(k) == v}
        cid = 'hold-' + head[:12]
        hashes = {}
        for side, files in [('base', a), ('head', b)]:
            for name, data in files.items():
                suffix = {'package.json': 'Manifest', lock: 'Lock'}.get(name, ':' + name)
                hashes[side + suffix] = digest(data)
                if save:
                    root = Path('receivers') / cid / side
                    root.mkdir(parents=True, exist_ok=True)
                    (root / name).write_bytes(data)
        return dict(id=cid, project=self.project, base=base, head=head, profile=profile,
                    managerVersion=manager, headManagerVersion=after[1], nodeRange=node,
                    changes=changed, retained=retained, manifest='package.json', lock=lock,
                    sha256=hashes, expected={'kind':'locked-upgrade',
                    'exactRootTargets':{p:y for p,(_,y) in changed.items()},
                    'evidence':'https://github.com/'+self.project+'/commit/'+head,
                    'scope':'root-direct-stable-lock', 'installOutcome':'UNVERIFIED'})

    def candidates(self, lock):
        history = subprocess.check_output(self.git + ['log', '--first-parent', '--format=%H', '--', lock]).decode().splitlines()
        for head in history[:90]:
            info = self.read(head, 'package.json')
            if not info:
                continue
            self.proc.stdin.write((head+'\n').encode())
            self.proc.stdin.flush()
            result = self.proc.stdout.readline().split()
            raw = self.proc.stdout.read(int(result[2])+1)
            parent = re.search(rb'^parent ([a-f0-9]{40})$', raw, re.M)
            if not parent:
                continue
            try:
                row = self.extract(head, parent[1].decode(), lock)
            except (KeyError, TypeError, ValueError, AttributeError, yaml.YAMLError):
                continue
            if row:
                yield row


def verify(input_file):
    rows = [json.loads(line) for line in input_file.read_text().splitlines()]
    if Counter(r['profile'] for r in rows) != Counter({p:15 for p in PROFILES}) or len({r['id'] for r in rows}) != 75:
        raise ValueError('expected 15 different cases per profile')
    for project in sorted({r['project'] for r in rows}):
        selection = [r for r in rows if r['project']==project]
        up = Upstream(project)
        if any(not re.fullmatch(r'[a-f0-9]{40}', r['head']) or r['lock'] not in LOCKS for r in selection):
            raise ValueError('invalid pin')
        up.fetch([r['head'] for r in selection])
        with up:
            for row in selection:
                base = subprocess.check_output(up.git+['rev-parse', '--verify', row['head']+'^1']).decode().strip()
                if up.extract(row['head'], base, row['lock'], save=True) != row:
                    raise ValueError('upstream mismatch '+row['id'])
    print('Verified', len(rows), 'first-parent lock transitions in', len({r['project'] for r in rows}), 'projects', digest(input_file.read_bytes()))


if __name__ == '__main__':
    arg = argparse.ArgumentParser()
    arg.add_argument('--verify', type=Path)
    arg.add_argument('--inventory', nargs=2)
    args = arg.parse_args()
    if args.verify:
        verify(args.verify)
    elif args.inventory:
        project, lock = args.inventory
        with Upstream(project) as repo:
            for row in repo.candidates(lock):
                print(json.dumps(row, sort_keys=True))
