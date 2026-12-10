"""Offline verification of a pinned native wave. Absence, ambiguity and refusal are distinct."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys

HERE = Path(__file__).resolve().parent
PASS = {'NO_CHANGE', 'PASS_REPAIRED'}
VERSIONS = {'chromium': '139.0.7258.5', 'firefox': '140.0.2', 'webkit': '26.0'}
VITESSE = ['empty input disables Go', 'name input navigates to encoded dynamic route',
           'Back restores home route', 'Enter preserves Unicode and reserved path characters',
           'production CSS button visible; no page errors']
ADDENDUM = json.loads((HERE / 'infrastructure-addendum-v1.json').read_text())
MANAGER_BIN = {'npm': 'npm11/bin/npm-cli.js', 'yarn1': 'yarn1/bin/yarn.js',
               **{name: name + '/bin/pnpm.cjs' for name in ('pnpm9', 'pnpm10', 'pnpm10react')}}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def bind_files(root, report):
    indexed = {}
    for item in report['files']:
        name = item['path']
        path = root / name
        require(not PurePosixPath(name).is_absolute() and '\\' not in name
                and name == PurePosixPath(name).as_posix() and '..' not in PurePosixPath(name).parts
                and path.resolve().is_relative_to(root.resolve()) and not path.is_symlink(), 'RECEIPT_PATH_ESCAPE')
        require(name not in indexed and name != 'receipt.json', 'DUPLICATE_RECEIPT_INPUT')
        require(path.is_file() and path.stat().st_size == item['bytes'] and sha(path) == item['sha256'],
                'RECEIPT_CONTENT_MISMATCH')
        indexed[name] = item
    require(set(indexed) == {p.relative_to(root).as_posix() for p in root.rglob('*')
                             if p.is_file() and p != root / 'receipt.json'}, 'INCOMPLETE_RECEIPT_INDEX')
    return indexed


def normalize(command, manager, phase):
    """Only checkout prefixes may vary; never drop semantically significant arguments."""
    cmd = [s.replace('\\', '/') for s in command]
    if len(cmd) >= 2 and cmd[0] == 'node':
        if cmd[1].endswith('/fixtures/' + HERE.name + '/tools/node_modules/' + MANAGER_BIN[manager]):
            return ['MANAGER', *cmd[2:]]
        if len(cmd) == 5 and cmd[1].endswith('/fixtures/' + HERE.name + '/browser.cjs'):
            require(cmd[2].endswith('/' + phase) and cmd[4].endswith('/' + phase + '/' + cmd[3] + '.json'),
                    'BROWSER_COMMAND_MISMATCH')
            return ['BROWSER', cmd[3]]
    if len(cmd) == 4 and cmd[:3] == ['git', 'apply', '--whitespace=nowarn']:
        prefix = '/fixtures/' + HERE.name + '/'
        require(prefix in cmd[-1], 'PATCH_COMMAND_MISMATCH')
        return ['PATCH', cmd[-1].split(prefix)[-1]]
    return cmd


def commands_for(case, project, phase, cell):
    commands = []
    for field, path, log in [
        ('baselinePrerequisitePatch', 'baseline-repairs/' + case['project'] + '.patch', 'baseline-prerequisite.log'),
        ('browserObserver', 'browser-observers/' + case['id'] + '.patch', 'observer.log'),
        ('patch', 'repairs/' + case['id'] + '.patch', 'patch.log'),
    ]:
        patch = HERE / path
        if patch.exists() and (field != 'patch' or phase['phase'] == 'repaired'):
            require(phase.get(field) == {'path': path, 'sha256': sha(patch), 'bytes': patch.stat().st_size},
                    'PATCH_IDENTITY_MISMATCH:' + field)
            commands.append((['PATCH', path], log))
        else:
            require(field not in phase, 'UNDECLARED_PATCH')
    manager = project['manager']
    if manager == 'npm':
        install = ['ci', '--ignore-scripts', '--no-audit', '--no-fund', '--strict-peer-deps', '--registry=https://registry.npmjs.org/']
    elif manager.startswith('pnpm'):
        install = ['install', '--frozen-lockfile', '--ignore-scripts', '--config.registry=https://registry.npmjs.org/']
    else:
        install = ['install', '--frozen-lockfile', '--ignore-scripts', '--non-interactive', '--network-timeout', '60000']
    commands.append((['MANAGER', *install], 'install.log'))
    commands.extend((cmd, f'check-{i:02d}.log') for i, cmd in enumerate(case['checks']))
    if case.get('browser'):
        commands.extend((['BROWSER', engine], engine + '.log') for engine in cell['browsers'])
    return commands


def check_behavior(root, phase, case, cell, indexed):
    folder = root / phase['phase']
    def log(index):
        raw = (folder / f'check-{index:02d}.log').read_text(encoding='utf-8', errors='replace')
        return re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', raw)
    cid = case['id']
    if cid in {'R01', 'D01'}:
        require('188 passed' in log(0) and '2 skipped' in log(0), 'INCOMPLETE_VITEST_SUITE')
    if cid in {'R02', 'D02'}:
        require(all(marker in log(0) for marker in ('15 passed, 15 total', '247 passed, 250 total',
                                                     '11 passed, 11 total')), 'INCOMPLETE_JEST_SUITE')
    if cid == 'E02':
        require('716 passing' in log(1), 'INCOMPLETE_RULE_SUITE')
    if cid == 'T01':
        require(any(x['path'].endswith('.d.ts') and x['bytes'] for x in phase['outputs']), 'MISSING_DECLARATIONS')
    if cid in {'T02', 'V02'}:
        require('dist/index.d.ts' in log(1) and 'dist/index.js' in log(1), 'MISSING_PLUGIN_BUILD')
    if cid == 'T02':
        require('tsc -p scripts && tsc -p playground && tsc -p packages/plugin-react' in log(2), 'MISSING_WORKSPACE_TYPECHECK')
    for engine in cell['browsers']:
        name = phase['phase'] + '/' + engine + '.json'
        require(name in indexed, 'MISSING_BROWSER_RECEIPT')
        observed = json.loads((root / name).read_text())
        require(observed.get('engine') == engine and observed.get('browserVersion') == VERSIONS[engine]
                and observed.get('node') == 'v' + cell['node'], 'BROWSER_IDENTITY_MISMATCH')
        if cid == 'V02':
            require(observed.get('production') is True and observed.get('spec') == 'react.spec.ts'
                    and '3 passed' in log(2) and '3 skipped' in log(2), 'MISSING_UPSTREAM_BROWSER_ASSERTIONS')
        else:
            require(observed.get('status') == 'PASS' and observed.get('checks') == VITESSE,
                    'MISSING_BROWSER_ASSERTIONS')
            assets = [{'file': x['path'].removeprefix('dist/assets/'), 'bytes': x['bytes'], 'sha256': x['sha256']}
                      for x in phase['outputs'] if x['path'].startswith('dist/assets/')]
            require(assets == observed.get('assets') and any(x['file'].endswith('.css') for x in assets)
                    and sum(x['file'].endswith('.js') for x in assets) >= 2, 'BROWSER_ASSET_MISMATCH')
            require(json.loads((folder / (engine + '.log')).read_text()) == observed, 'BROWSER_LOG_MISMATCH')


def validate(report, root, case, project, cell):
    require(report.get('schema') == 1 and report.get('runnerSha256') == sha(HERE / 'replay.py')
            and report.get('toolsLockSha256') == sha(HERE / 'tools/package-lock.json'), 'RUNNER_IDENTITY_MISMATCH')
    require(report.get('caseId') == case['id'] and report.get('sourceCommit') == project['commit']
            and report.get('repository') == project['repository'] and report.get('scope') == case['scope']
            and report.get('sourceTree') == ADDENDUM['sourceTrees'][case['project']], 'SOURCE_IDENTITY_MISMATCH')
    require(report.get('cohortSha256') == sha(HERE / 'cohort-v1.json')
            and report.get('matrixSha256') == ADDENDUM['originalMatrixSha256'] == sha(HERE / 'matrix-v1.json')
            and report.get('addendumSha256') == sha(HERE / 'infrastructure-addendum-v1.json'), 'PLAN_IDENTITY_MISMATCH')
    require(report.get('node') == 'v' + cell['node'] and report.get('managerVersion') == cell['managerVersion']
            and report.get('manager') == project['manager'] and report.get('requestedBrowsers') == cell['browsers'],
            'TOOLCHAIN_IDENTITY_MISMATCH')
    require(report['platform'] == {'linux': 'Linux', 'win32': 'Windows', 'darwin': 'Darwin'}[cell['platform']],
            'NATIVE_PLATFORM_MISMATCH')
    require(report['architecture'] in {'x64': {'x86_64', 'AMD64', 'amd64'}, 'arm64': {'arm64', 'aarch64'}}[cell['arch']],
            'NATIVE_ARCHITECTURE_MISMATCH')
    provenance = report['provenance']
    require(provenance['RECEIVING_CELL'] == cell['id'] and provenance['RECEIVING_IMAGE'] == ADDENDUM['retryRunner'].get(cell['id'], cell['os'])
            and re.fullmatch(r'[0-9]+', provenance['GITHUB_RUN_ID'] or '')
            and re.fullmatch(r'[0-9a-f]{40}', provenance['GITHUB_SHA'] or '')
            and re.fullmatch(r'[1-9][0-9]*', provenance['GITHUB_RUN_ATTEMPT'] or ''), 'NATIVE_PROVENANCE_MISMATCH')
    indexed = bind_files(root, report)
    if report['status'] not in PASS:
        return report['status']
    acquisition = json.loads((HERE / 'acquisition' / case['project'] / 'result.json').read_text())
    baseline, target = acquisition['baseline'], acquisition['targets'][case['id']]
    phases = report['phases']
    expected = ['baseline', 'target']
    if report['status'] == 'PASS_REPAIRED':
        expected = ['baseline', 'target' if target['status'] == 'FROZEN' else 'target-resolution', 'repaired']
    require([p['phase'] for p in phases] == expected and phases[0]['status'] == phases[-1]['status'] == 'PASS',
            'MISSING_BASELINE_OR_FINAL_PASS')
    require(report['evidenceLevel'] == ('typecheck' if case['id'].startswith('T') else 'behavior'), 'EVIDENCE_LEVEL_MISMATCH')
    original_lock = next(x['sha256'] for x in baseline['inputs'] if x['sourcePath'] == project['lock'])
    require(report['negativeControls'] == [{'kind': 'wrong-lock-digest', 'status': 'PASS',
             'reason': 'INPUT_DIGEST_MISMATCH', 'artifactSha256': original_lock}], 'MISSING_NEGATIVE_CONTROL')
    final_inputs = target['inputs']
    if target['status'] != 'FROZEN':
        repair = json.loads((HERE / 'acquisition' / case['project'] / (case['id'] + '-repair1.json')).read_text())
        require(len(phases) == 3 and phases[1] == {'phase': 'target-resolution', 'status': 'RESOLUTION_FAILED',
                'commands': [target], 'inputs': target['inputs']} and target['exitCode'] != 0
                and sha(HERE / target['log']) == target['logSha256'] and repair['status'] == 'FROZEN'
                and report.get('repairInputAcquisition') == repair and phases[-1].get('dependencyRepair') ==
                {k: repair[k] for k in ('reason', 'changedDependencies')}, 'RESOLUTION_REPAIR_MISMATCH')
        final_inputs = repair['inputs']
    elif len(phases) == 3:
        require(case['id'] == 'D02' and phases[1]['status'] == 'CHECK_FAILED'
                and phases[1]['commands'][-1]['exitCode'] != 0 and phases[-1].get('patch')
                and "Cannot find module '@testing-library/jest-dom/extend-expect'" in
                (root / 'target/check-00.log').read_text(errors='replace'), 'MISSING_ORIGINAL_FAILURE')
    require(re.fullmatch('[a-f0-9]{64}', phases[0]['sourceArchiveSha256']), 'SOURCE_ARCHIVE_DIGEST_MISSING')
    for phase in phases:
        name = phase['phase']
        if name == 'target-resolution':
            continue
        require(phase['sourceArchiveSha256'] == phases[0]['sourceArchiveSha256'], 'SOURCE_ARCHIVE_MISMATCH')
        inputs = baseline['inputs'] if name == 'baseline' else final_inputs
        require(phase.get('inputs') == inputs and all(sha(HERE / x['path']) == x['sha256'] for x in inputs), 'INPUT_IDENTITY_MISMATCH')
        lock = next(x['sha256'] for x in inputs if x['sourcePath'] == project['lock'])
        require(phase['lockSha256'] == lock and (phase['status'] != 'PASS' or phase['lockAfterChecksSha256'] == lock), 'LOCK_CHANGED')
        for package, versions in case['changes'].items():
            found = phase['installedDependencies'].get(package, {})
            require(found.get('name') == package and found.get('version') == versions[0 if name == 'baseline' else 1]
                    and re.fullmatch('[a-f0-9]{64}', found.get('manifestSha256', '')), 'INSTALLED_IDENTITY_MISMATCH')
        expected_commands = commands_for(case, project, phase, cell)
        require(len(phase['commands']) == len(expected_commands), 'MISSING_DECLARED_CHECK')
        for i, (cmd, (expected_cmd, filename)) in enumerate(zip(phase['commands'], expected_commands)):
            must_fail = phase['status'] != 'PASS' and i == len(expected_commands) - 1
            require((cmd['exitCode'] != 0) == must_fail, 'PROMOTED_FAILED_COMMAND')
            require(normalize(cmd['command'], project['manager'], name) == expected_cmd, 'COMMAND_IDENTITY_MISMATCH')
            require(indexed.get(name + '/' + filename) == cmd['log'], 'UNBOUND_COMMAND_LOG')
        if phase['status'] == 'PASS':
            check_behavior(root, phase, case, cell, indexed)
    return report['status']


def collect(source, output, *, expected_provenance=None):
    import managers
    output.mkdir(parents=True, exist_ok=False)
    cohort = json.loads((HERE / 'cohort-v1.json').read_text())
    matrix = json.loads((HERE / 'matrix-v1.json').read_text())
    cells, contexts = [], []
    identities = set()

    def read(prefix, row, verify):
        name = prefix + row['id']
        paths = list(source.glob(name + '-attempt-*/receipt.json'))
        entry = {'id': row['id'], 'inputs': row, 'status': 'MISSING'}
        if len(paths) > 1:
            entry.update(status='AMBIGUOUS', reason='Review each attempt separately; never overwrite an original outcome.')
        if len(paths) != 1:
            return entry
        path = paths[0]
        try:
            report = json.loads(path.read_text())
            provenance = report['provenance']
            identity = tuple(provenance[k] for k in ('GITHUB_RUN_ID', 'GITHUB_RUN_ATTEMPT', 'GITHUB_SHA'))
            require(all(identity) and path.parent.name == name + '-attempt-' + identity[1], 'ARTIFACT_ATTEMPT_MISMATCH')
            require(provenance['RECEIVING_CELL'] == row['id'], 'NATIVE_CELL_MISMATCH')
            if expected_provenance:
                require(identity == tuple(expected_provenance), 'WORKFLOW_MISMATCH')
            identities.add(identity)
            entry['status'] = verify(report, path.parent)
            entry['receipt'] = {'path': path.relative_to(source).as_posix(), 'sha256': sha(path), 'bytes': path.stat().st_size}
            entry['provenance'] = provenance
        except Exception as exc:
            entry.update(status='REJECTED', reason=str(exc))
        return entry

    for cell in matrix['rows']:
        case = next(x for x in cohort['cases'] if x['id'] == cell['case'])
        project = cohort['projects'][case['project']]
        entry = read('receiving-', cell, lambda report, root: validate(report, root, case, project, cell))
        entry['case'] = cell['case']
        entry['effectiveRunner'] = ADDENDUM['retryRunner'].get(cell['id'], cell['os'])
        cells.append(entry)
    accepted = {entry['id']: entry for entry in cells if entry['status'] in PASS}
    for row in matrix['managerRows']:
        def verify_manager(report, root):
            require(report['provenance']['RECEIVING_IMAGE'] == 'ubuntu-24.04', 'MANAGER_IMAGE_MISMATCH')
            status = managers.validate(report, root, row)
            if 'cell' in row:
                native = accepted.get(row['cell'])
                require(native and native['case'] == row['case'] and native['inputs']['managerVersion'] == row['version'],
                        'MISSING_MATCHED_NATIVE_EXECUTION')
            return status
        entry = read('receiving-manager-', row, verify_manager)
        if row.get('cell') in accepted:
            entry['linkedExecution'] = accepted[row['cell']]['receipt']
            entry['linkedExecutionResult'] = accepted[row['cell']]['status']
        contexts.append(entry)
    valid = len(accepted) == len(cells) and len(identities) == 1 and all(
        x['status'] == ('UNSUPPORTED' if x['inputs']['manager'] == 'pnpm' or x['inputs']['mode'] == 'pnp' else 'PASS')
        for x in contexts)
    result = {'schema': 1, 'status': 'PASS' if valid else 'INCOMPLETE',
              'cohortSha256': sha(HERE / 'cohort-v1.json'), 'matrixSha256': sha(HERE / 'matrix-v1.json'),
              'addendumSha256': sha(HERE / 'infrastructure-addendum-v1.json'), 'workflowIdentities': sorted(identities),
              'cells': cells, 'managerRows': contexts}
    (output / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    manifest = [{'path': p.relative_to(source).as_posix(), 'bytes': p.stat().st_size, 'sha256': sha(p)}
                for p in sorted(source.rglob('*')) if p.is_file()]
    (output / 'manifest.json').write_text(json.dumps({'schema': 1, 'files': manifest}, indent=2) + '\n')
    return result


if __name__ == '__main__':
    provenance = [os.environ.get(k) for k in ('GITHUB_RUN_ID', 'GITHUB_RUN_ATTEMPT', 'GITHUB_SHA')]
    summary = collect(Path(sys.argv[1]), Path(sys.argv[2]), expected_provenance=provenance if all(provenance) else None)
    for row in summary['cells'] + summary['managerRows']:
        print(row['id'], row['status'], row.get('reason', ''), flush=True)
    sys.exit(0 if summary['status'] == 'PASS' else 1)
