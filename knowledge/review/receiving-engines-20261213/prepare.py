"""Extend a reviewed corpus in a separate preview directory using four pinned engine transitions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path.cwd() / 'cache'))
from evidence_scopes import annotate_corpus, input_manifest, record_digest
from shards_v4 import typed_from_reviewed

FIXTURE = 'fixtures/receiving-engines-20261213'
FILES = ('v2/records.json', 'v3/evidence-scopes.json', 'v4/predicates.json', 'coverage-inputs.json')
CHECK = f'{FIXTURE}/check.cjs'
CONTROLS = (
    'assert.throws(() => verify(row, { ...target, lock: row.base.lock }))',
    'assert.throws(() => verify(row, { ...target, release: row.base.release }))',
)


# Stable Node versions covered by the source range and excluded by the target.
SOURCE_ONLY_NODE = {
    ('^12.22.0 || ^14.17.0 || >=16.0.0', '^18.18.0 || ^20.9.0 || >=21.1.0'):
        '^12.22.0 || ^14.17.0 || >=16.0.0 <18.18.0 || >=19.0.0 <20.9.0 || >=21.0.0 <21.1.0',
    ('^18.18.0 || ^20.9.0 || >=21.1.0', '^20.19.0 || ^22.13.0 || >=24'):
        '^18.18.0 || >=20.9.0 <20.19.0 || >=21.1.0 <22.13.0 || >=23.0.0 <24.0.0',
    ('>=6.9.0', '^22.18.0 || >=24.11.0'):
        '>=6.9.0 <22.18.0 || >=23.0.0 <24.11.0',
}


def require(value, message):
    if not value:
        raise ValueError(message)


def git(*args):
    return subprocess.check_output(['git', *args], timeout=30)


def encode(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode()


def migration(row, source, digest, claim):
    package, before, target, manager = (row[k] for k in ('package', 'from', 'to', 'profile'))
    old_node, new_node = (row[arm]['release']['node'] for arm in ('base', 'target'))
    conflict = SOURCE_ONLY_NODE[(old_node, new_node)]
    summary = (f"{package}@{target} declares engines.node {new_node}. {package}@{before} declares {old_node}. "
               f"Node {row['oldOnlyNode']} satisfies the source requirement and fails the target requirement. "
               "The release manifests and receiver lock agree. Installation and behavior remain unverified.")
    id_part = package.removeprefix('@').replace('/', '-')
    record = dict(schema=2, id=f'receiver13-engine-{manager}-{id_part}-{before}-{target}',
                  kind='incompatibility', package=package, fromMajor=int(before.split('.')[0]),
                  toMajor=int(target.split('.')[0]), packageManagers=[manager],
                  verifiedTransitions=[{'from': before, 'to': target}],
                  title=f'Check Node before upgrading {package} to {target}', summary=summary,
                  conditions=[f'The owning package uses {manager}.',
                              f'The observed Node version satisfies the source requirement and is excluded by {new_node}.'],
                  actions=[f'Run node --version using the install and build runtime. Align Node to {new_node} '
                           f'before upgrading {package} to {target}, or keep {package}@{before} while aligning Node.'],
                  verification=[f"{row['project']} receiver lock: https://github.com/{row['project']}/commit/{row['target']['commit']}",
                                f"Release engines: https://github.com/{row['target']['release']['project']}/blob/"
                                f"{row['target']['release']['commit']}/{row['target']['release']['path']}"],
                  negativeControls=[dict(name='reject-old-lock', expected='reject', fixtureAssertion=CONTROLS[0]),
                                    dict(name='reject-old-release', expected='reject', fixtureAssertion=CONTROLS[1])],
                  evidence=dict(source=source, fixtureSha256=digest, claim=claim))
    if package == 'eslint':
        invocation = 'npm exec -- eslint' if manager == 'npm' else 'pnpm exec eslint'
        record['verification'].append(f'Resolve ESLint {target} from the owning package, then run '
                                      f'{invocation} --print-config against an existing linted file and run the recipient lint checks.')
    else:
        record['actions'].append('If the project retains @babel/preset-env@7.29.2, its ^7.0.0-0 peer excludes '
                                 '@babel/core@8.0.6. Align the preset to a release with a Babel 8 peer. '
                                 'The receiver selected @babel/preset-env@8.0.6.')
        record['verification'].append('Compare the selected preset and plugin peers in the owning lock, '
                                      'then run the recipient Babel build on the aligned Node runtime.')
    applicability = dict(schema=1, predicates=[
        dict(id='owning-manager', kind='PACKAGE_MANAGER', names=[manager], modes=[manager], conditionIndex=0),
        dict(id='node-engine-conflict', kind='NODE_VERSION', range=conflict, conditionIndex=1),
    ])
    return record, applicability


def prepare(source, base, out):
    require(source == git('rev-parse', '--verify', f'{source}^{{commit}}').decode().strip(), 'exact evidence commit required')
    git('merge-base', '--is-ancestor', source, 'HEAD')
    fixture = git('show', f'{source}:{CHECK}')
    digest = sha256(fixture).hexdigest()
    evidence = json.loads(git('show', f'{source}:{FIXTURE}/evidence.json'))
    require(evidence['fixtureSha256'] == digest, 'fixture hash drift')
    rows = json.loads(git('show', f'{source}:{FIXTURE}/observations.json'))['observations']
    corpus, scopes, ledger, config = [json.loads((base / 'knowledge' / name).read_bytes()) for name in FILES]
    catalog = dict(source=f'https://github.com/levencode-labs/deploom-npm/blob/{source}/{CHECK}',
                   fixtureSha256=digest, inputRoots=[FIXTURE], inputs=input_manifest(source, [FIXTURE]), records=[])
    predicates = {}
    require(len(rows) == len(evidence['claims']) == 4, 'expected four independently checked transitions')
    for row, claim in zip(rows, evidence['claims'], strict=True):
        package, before, target = (row[k] for k in ('package', 'from', 'to'))
        anchor = '|'.join((package, before, target))
        require(claim == dict(package=package, **{'from': before, 'to': target}, check='test', outcome='passed')
                and all(part.encode() in fixture for part in (anchor, *CONTROLS)), 'unreviewed fixture claim')
        record, applicability = migration(row, catalog['source'], digest, claim)
        corpus['records'].append(record)
        catalog['records'].append(dict(id=record['id'], recordSha256=record_digest(record),
                                       level='source-pinned-metadata', basis=dict(path=CHECK, contains=anchor)))
        predicates[record['id']] = applicability
    scopes['sources'].append(catalog)
    config['trustedCommit'] = source
    scoped = annotate_corpus(encode(corpus), encode(scopes), trusted_commit=source)
    for row in json.loads(scoped)['records']:
        if row['id'] in predicates:
            ledger['bindings'].append(dict(id=row['id'], scopedRecordSha256=record_digest(row),
                                           applicability=predicates[row['id']]))
    typed = typed_from_reviewed(scoped, encode(ledger))
    out.mkdir(parents=True, exist_ok=False)
    for filename, obj in zip(FILES, (corpus, scopes, ledger, config), strict=True):
        path = out / 'knowledge' / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(encode(obj))
    print(json.dumps(dict(source=source, newRecords=len(predicates), records=len(corpus['records']),
                          v4Sha256=sha256(typed).hexdigest())))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('--base', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    prepare(args.source, args.base.resolve(), args.output.resolve())
