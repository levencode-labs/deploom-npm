"""Recompute signed-record coverage from the immutable real receiving-project wave.

The API response is retained review evidence, not a GitHub signature. Bind every
original ZIP and replay the same fail-closed collector used by the qualification
workflow. No network, manager, fixture build or browser execution happens here.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile

FIXTURE = 'fixtures/receiving-project-wave-20261210'
MATRIX = 'receiving-projects-20261210'
REPOSITORY = 'levencode-labs/deploom-npm'
OS = {'linux': 'Linux', 'win32': 'Windows', 'darwin': 'macOS'}
BROWSER = {'chromium': 'Chromium', 'firefox': 'Firefox', 'webkit': 'WebKit'}


def require(value, reason):
    if not value:
        raise ValueError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def file_digest(path, limit=2_000_000):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit, 'Invalid retained input')
    return digest(path.read_bytes())


def verified_imports(root, commit, manifest):
    fixture = root / FIXTURE
    # Import only fixed verifier paths. An evidence manifest cannot select an
    # executable file. Bind the exact verifier, runner and workflow blobs first.
    inputs = [FIXTURE + '/' + name for name in ('collect.py', 'verify_native.py', 'managers.py',
              'replay.py', 'browser.cjs', 'check.cjs', 'evidence.json', 'support-contract.json',
              'cohort-v1.json', 'matrix-v1.json', 'infrastructure-addendum-v1.json', 'tools/package-lock.json')]
    inputs.append('.github/workflows/receiving-project-wave.yml')
    expected = {}
    for name in inputs:
        original = subprocess.check_output(['git', 'show', commit + ':' + name], cwd=root, timeout=20)
        expected[name] = digest(original)
        require(file_digest(root / name) == expected[name], 'Receiving verifier or runner changed: ' + name)
    require(expected == manifest['verification']['inputs'], 'Receiving verifier input manifest differs')
    original_path = sys.path[:]
    sys.path.insert(0, str(fixture))
    try:
        import collect
        import verify_native
        import managers
        import replay
        for module in (collect, verify_native, managers, replay):
            require(Path(module.__file__).resolve() == fixture / (module.__name__ + '.py'), 'Wrong verifier module')
    finally:
        sys.path[:] = original_path
    return collect, verify_native


def collect_portably(collector, source, target):
    # The pinned collector used the runner's default encoding and path order.
    # Replay its inputs as UTF-8 and standardize only its freshly generated outputs.
    run = ('from pathlib import Path; import sys; '
           'sys.path.insert(0, sys.argv[1]); from collect import collect; '
           'collect(Path(sys.argv[2]), Path(sys.argv[3]))')
    subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', '-c', run,
                    str(collector.parent), str(source), str(target)],
                   check=True, timeout=60)
    summary = target / 'summary.json'
    text = summary.read_text(encoding='utf-8')
    result = json.loads(text)
    summary.write_text(text, encoding='utf-8', newline='\n')

    manifest = target / 'manifest.json'
    files = json.loads(manifest.read_bytes())
    files['files'].sort(key=lambda row: row['path'])
    manifest.write_text(json.dumps(files, indent=2) + '\n', encoding='utf-8', newline='\n')
    return result


def verify(root, folder, manifest, rows):
    root, folder = root.resolve(), folder.resolve()
    commit = manifest['source']['commit']
    run_id = manifest['qualification']['workflowRunId']
    canonical_url = f'https://github.com/{REPOSITORY}/actions/runs/{run_id}'
    require(manifest['matrix'] == MATRIX and manifest['qualification']['workflowUrl'] == canonical_url
            and manifest['qualification']['requiredLegs'] == 24, 'Receiving qualification identity differs')
    collector, native = verified_imports(root, commit, manifest)
    for name in ('github-observation.json', 'artifact-identity.json', 'acceptance.json'):
        require(file_digest(folder / name) == manifest['verification']['files'][name], 'Receiving observation differs: ' + name)
    run, jobs, artifacts = native.read_observation(folder, run_id, commit)
    require(len(jobs) == 26 and len(artifacts) == 25, 'Incomplete receiving native/manager matrix')
    attempt = str(run['run_attempt'])
    observations, platforms, browsers = [], defaultdict(set), defaultdict(set)
    linked = {row['id']: row for row in rows if row['id'].startswith('receiving-20261210-')}
    require(len(linked) == 10, 'Missing or extra reviewed receiving-project card')
    source = f'https://github.com/{REPOSITORY}/blob/{commit}/{FIXTURE}/check.cjs'
    cohort = json.loads((root / FIXTURE / 'cohort-v1.json').read_bytes())
    checks = json.loads((root / FIXTURE / 'evidence.json').read_bytes())
    claims = {case['id']: claim for case, claim in zip(cohort['cases'], checks['claims'], strict=True)}
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        source_dir = directory / 'artifacts'
        source_dir.mkdir()
        native.materialize(folder, source_dir, artifacts, run)
        published = directory / 'original-summary'
        shutil.move(source_dir / ('receiving-wave-summary-attempt-' + attempt), published)
        target = directory / 'verification'
        result = collect_portably(Path(collector.__file__).resolve(), source_dir, target)
        require(result['status'] == 'PASS' and len(result['cells']) == 14 and len(result['managerRows']) == 10,
                'Receiving coverage requires both parts of the frozen matrix')
        require(tuple(result['workflowIdentities'][0][:2]) == (str(run_id), attempt), 'Receiving workflow identity differs')
        require((published / 'summary.json').read_bytes() == (target / 'summary.json').read_bytes()
                == (folder / 'acceptance.json').read_bytes(), 'Receiving acceptance differs')
        require((published / 'manifest.json').read_bytes() == (target / 'manifest.json').read_bytes(),
                'Receiving execution files differ')
        referenced_jobs = set()
        for entry in result['cells'] + result['managerRows']:
            cell = entry['inputs']
            profile = 'kind' in cell
            prefix = 'manager (' if profile else 'recipient ('
            matching = [j for j in jobs if j['name'].startswith(prefix + cell['id'] + ',')]
            image = 'ubuntu-24.04' if profile else entry['effectiveRunner']
            require(len(matching) == 1 and matching[0]['labels'] == [image] and matching[0]['runner_name'],
                    'Receiving native job not bound to exact runner')
            job = matching[0]
            require(job['id'] not in referenced_jobs, 'Reused receiving job')
            referenced_jobs.add(job['id'])
            file = source_dir / entry['receipt']['path']
            report = json.loads(file.read_bytes())
            archive = folder / 'archives' / (file.parent.name + '.zip')
            artifact = next(a for a in artifacts if a['name'] == file.parent.name)
            observation = {'suite': 'manager-profile' if profile else 'real-receiving-project',
                           'case': cell['id'], 'manager': cell['manager'], 'jobId': job['id'],
                           'platform': 'Linux' if profile else OS[cell['platform']],
                           'arch': 'x64' if profile else cell['arch'], 'runner': image,
                           'node': cohort['toolchain']['node'], 'version': cell.get('version') or cell['managerVersion'],
                           'mode': cell['mode'], 'status': entry['status'], 'recordIds': [],
                           'artifactId': artifact['id'], 'report': archive.relative_to(root).as_posix(),
                           'reportSha256': file_digest(archive), 'receiptSha256': file_digest(file)}
            if profile:
                observation.update(authoritativeSupported=report['authoritativeSupported'], refusalCode=report['refusalCode'],
                                   execution=report['execution'], linkedExecutionResult=entry.get('linkedExecutionResult'))
            else:
                case = next(x for x in cohort['cases'] if x['id'] == cell['case'])
                identity = 'receiving-20261210-' + case['id'].lower() + '-' + case['project']
                row = linked[identity]
                manager = 'yarn' if cell['manager'].startswith('yarn') else 'pnpm' if cell['manager'].startswith('pnpm') else 'npm'
                expected_level = 'typecheck' if case['id'].startswith('T') else 'fixture-behavior'
                require(row['packageManagers'] == [manager] and row['evidence']['source'] == source
                        and row['evidence']['claim'] == claims[case['id']] and row['evidenceScope']['level'] == expected_level,
                        'Receiving claim does not bind its exact source, manager and evidence scope')
                observation.update(manager=manager, recordIds=[identity], browsers=[])
                platforms[observation['platform']].add(identity)
                for engine in cell['browsers']:
                    browsers[BROWSER[engine]].add(identity)
                    observation['browsers'].append({'name': BROWSER[engine], 'version': collector.VERSIONS[engine],
                                                    'physicalDevice': False, 'viewports': ['desktop']})
            observations.append(observation)
    require(len(referenced_jobs) == 24 and len(observations) == 24, 'Receiving job count differs')
    return {'input': {'path': (folder / 'manifest.json').relative_to(root).as_posix(),
                      'sha256': file_digest(folder / 'manifest.json')},
            'matrix': MATRIX, 'sourceCommit': commit, 'runId': run_id, 'workflowUrl': canonical_url,
            'acceptanceSha256': file_digest(folder / 'acceptance.json'), 'verifiedLegs': len(observations),
            'platforms': {key: sorted(ids) for key, ids in sorted(platforms.items())},
            'browsers': {key: sorted(ids) for key, ids in sorted(browsers.items())}, 'observations': observations}
