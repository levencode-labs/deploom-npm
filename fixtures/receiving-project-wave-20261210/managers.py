"""Replay the ten predeclared manager contexts without inferring product support.

The four npm/pnpm profiles link to separately admitted native case receipts.
Yarn Classic/Berry node-modules run frozen upstream checks here. PnP is strictly
a topology refusal: neither an install nor a runtime pass is asserted for it.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay

CORE = '209c5026c3b029a84677104756659ce985ac341b'
CORE_FILES = {
    'project_topology.py': '2ff960672379ec74264980e7fdea2fc95cf7570c95dd6362d01cb03bb7bf6772',
    'package_manager_profile.py': '17c0aa5f01cd6d73b5bfee2c468fd36b42696b09e2f1c2d54c54f34a75e74efe',
    'git_identity.py': '574990a240d64a95c36b6d8bdba1a31d1910806884d69f8b390a9ddf6d9bb25a',
    'workspace_glob.py': 'a36e32e65978f082fb15a5b36db0126fc0dc498939e7c4bc6fc444d2602d60e1',
}
PLAN = {
    'cohort-v1.json': '2034a80dc6645c0e87b6009de912229c0398c62b19bcbd15effdb13b4ce06801',
    'matrix-v1.json': '204cdd196a566ec9a03839324ad8cf5fbe7165638936bef0ff90bf6a67d06de8',
}
COHORT = replay.COHORT
MATRIX = json.loads((HERE / 'matrix-v1.json').read_text())
CONTRACT = json.loads((HERE / 'support-contract.json').read_text())
PROVENANCE = ('GITHUB_RUN_ID', 'GITHUB_RUN_ATTEMPT', 'GITHUB_SHA', 'RECEIVING_IMAGE',
              'RECEIVING_CELL', 'ImageOS', 'ImageVersion')
PEER_PATCH = HERE / 'baseline-repairs/react-testing-library.patch'
HEX = re.compile(r'[a-f0-9]{64}')
EXPECTED_PACKAGES = {
    'workspace': {'eslint': '9.28.0', '@eslint/js': '9.28.0'},
    'peer-resolution': {'react': '19.0.0', 'react-dom': '19.0.0'},
}
WORKSPACE_ORACLES = {
    'workspace-typescript': {
        'readme': 'examples/typescript/README.md',
        'sha256': '6084ab98813308c2b9af36d8b4fa1b498783f9a417e60f04ddbe33a5265dcc84',
        'findings': [['6:22', '@typescript-eslint/no-wrapper-object-types'], ['10:13', '@typescript-eslint/no-explicit-any']],
    },
    'workspace-react': {
        'readme': 'examples/react/README.md',
        'sha256': 'e65e2969a86fe36776158ccc7b02264a5dfdac92722899e9b330c78c2ad6a688',
        'findings': [['4:16', 'react/prop-types']],
    },
}


def require(condition, code):
    if not condition:
        raise ValueError(code)


def project_for(row):
    if 'project' in row:
        return row['project']
    return next(case['project'] for case in COHORT['cases'] if case['id'] == row['case'])


def context(row):
    require(row in MATRIX['managerRows'], 'UNDECLARED_MANAGER_ROW')
    for name, sha in PLAN.items():
        require(replay.digest(HERE / name) == sha, 'FROZEN_PLAN_CHANGED')
    require(CONTRACT['coreSource'] == CORE, 'CORE_PIN_CHANGED')
    name = project_for(row)
    project = COHORT['projects'][name]
    yarn = row['manager'] == 'yarn'
    acquisition = HERE / ('manager-acquisition' if yarn else 'acquisition') / (row['id'] if yarn else name) / 'result.json'
    data = json.loads(acquisition.read_text())
    if yarn:
        require(data['matrixRow'] == row and data['sourceCommit'] == project['commit'], 'MANAGER_ACQUISITION_IDENTITY')
        expected = 'FROZEN_REFUSAL_PROFILE' if row['mode'] == 'pnp' else 'FROZEN'
        require(data['status'] == expected, 'MANAGER_INPUT_NOT_FROZEN')
        entries = data['inputs']
    else:
        entries = data['baseline']['inputs']
    lock = {'yarn': 'yarn.lock', 'pnpm': 'pnpm-lock.yaml', 'npm': 'package-lock.json'}[row['manager']]
    inputs = {entry['sourcePath']: entry for entry in entries}
    require(len(inputs) == len(entries) and {lock, 'package.json'} <= inputs.keys(), 'MISSING_MANAGER_INPUT')
    allowed = {'package.json', lock, '.yarnrc.yml', 'pnpm-workspace.yaml'}
    if row['id'] == 'yarn-classic-workspace':
        allowed.update({'examples/typescript/package.json', 'examples/react/package.json'})
    for entry in entries:
        path = HERE / entry['path']
        require(path.resolve().is_relative_to(HERE) and entry['sourcePath'] in allowed, 'MANAGER_INPUT_PATH')
        require(path.stat().st_size == entry['bytes'] and replay.digest(path) == entry['sha256'], 'MANAGER_INPUT_DIGEST')
    key = 'yarn-' + row['mode'] if yarn else row['manager']
    profile = CONTRACT['profiles'][key]
    if row['mode'] == 'pnp':
        comparable = HERE / 'manager-inputs' / row['id'].replace('yarn-pnp-', 'yarn-berry-')
        require(all(replay.digest(comparable / field) == inputs[field]['sha256'] for field in ('package.json', lock)),
                'PNP_PROFILE_INPUT_IDENTITY')
    return {
        'row': row, 'project': name, 'repository': project['repository'], 'sourceCommit': project['commit'],
        'matrixSha256': PLAN['matrix-v1.json'], 'cohortSha256': PLAN['cohort-v1.json'],
        'coreSource': CORE, 'coreFiles': CORE_FILES, 'runnerSha256': replay.digest(Path(__file__)),
        'replaySha256': replay.digest(HERE / 'replay.py'), 'toolsLockSha256': replay.digest(HERE / 'tools/package-lock.json'),
        'supportContractSha256': replay.digest(HERE / 'support-contract.json'),
        'acquisitionSha256': replay.digest(acquisition), 'inputs': entries,
        'lock': lock, 'lockSha256': inputs[lock]['sha256'],
        'authoritativeSupported': profile['authoritativeSupported'], 'refusalCode': profile.get('reason'),
    }


def observe_core(core, root, row):
    require(subprocess.check_output(['git', '-C', str(core), 'rev-parse', 'HEAD'], text=True).strip() == CORE,
            'CORE_CHECKOUT_IDENTITY')
    for name, sha in CORE_FILES.items():
        require(replay.digest(core / name) == sha, 'CORE_MODULE_IDENTITY')
    sys.path.insert(0, str(core))
    import project_topology as topology
    observed = topology.resolve_project_topology(root, allow_discovery=False, require_supported=False)
    code = None
    try:
        admitted = topology.resolve_project_topology(root, allow_discovery=False, require_supported=True)
        require(admitted.key == observed.key, 'TOPOLOGY_CHANGED')
    except topology.ProjectTopologyError as error:
        code = error.code
    for name in CORE_FILES:
        require(Path(sys.modules[Path(name).stem].__file__).resolve() == (core / name).resolve(), 'CORE_MODULE_ORIGIN')
    workspace = [str(p.relative_to(root)).replace('\\', '/') for p in observed.workspace_member_manifests]
    return {'profile': observed.profile.as_dict(), 'topologyKey': observed.key, 'requireSupported': True,
            'refusalCode': code, 'workspaceManifests': workspace, 'lockfile': observed.lockfile.name}


def validate_core(observed, row, expected):
    profile = observed['profile']
    family = {'classic-node-modules': 'yarn-classic', 'berry-node-modules': 'yarn-berry', 'pnp': 'yarn-berry'}.get(row['mode'], row['manager'])
    require(observed['requireSupported'] is True and observed['refusalCode'] == expected['refusalCode'], 'CORE_REFUSAL_MISMATCH')
    require(profile['authoritativeSupported'] is expected['authoritativeSupported'] and
            profile['unsupportedCode'] == (expected['refusalCode'] or ''), 'CORE_SUPPORT_MISMATCH')
    require(profile['manager'] == row['manager'] and profile['family'] == family and
            profile['nodeLinker'] == ('pnp' if row['mode'] == 'pnp' else 'node-modules') and
            observed['lockfile'] == profile['lockfileName'] == expected['lock'], 'CORE_PROFILE_MISMATCH')
    if row['manager'] != 'npm':
        require(profile['declaredVersion'] == row['version'], 'MANAGER_VERSION_MISMATCH')
    require(HEX.fullmatch(observed['topologyKey']) and HEX.fullmatch(profile['key']), 'TOPOLOGY_KEY_MISSING')
    if row['kind'] == 'workspace':
        members = set(observed['workspaceManifests'])
        require('package.json' in members and len(members) >= 2, 'WORKSPACE_MEMBERS_MISSING')
        if expected['project'] == 'eslint-markdown':
            require({'examples/react/package.json', 'examples/typescript/package.json'} <= members, 'WORKSPACE_EXAMPLES_MISSING')


def yarn_tool(row):
    return 'yarn1' if row['mode'] == 'classic-node-modules' else 'yarn4'


def command_plan(row):
    if row['manager'] != 'yarn' or row['mode'] == 'pnp':
        return []
    install = (['install', '--frozen-lockfile', '--ignore-scripts', '--non-interactive', '--network-timeout', '60000']
               if yarn_tool(row) == 'yarn1' else ['install', '--immutable', '--mode=skip-build'])
    steps = [('version', ['YARN', '--version'])]
    if row['kind'] == 'peer-resolution':
        steps.append(('prerequisite', ['git', 'apply', '--whitespace=nowarn', 'PEER_PATCH']))
    steps.append(('install', ['YARN', *install]))
    if yarn_tool(row) == 'yarn4':
        steps.append(('peer-requirements', ['YARN', 'explain', 'peer-requirements']))
    if row['kind'] == 'workspace':
        steps.extend([('build', ['YARN', 'run', 'build']),
                      ('mocha', ['node', 'node_modules/mocha/bin/mocha.js', 'tests/**/*.test.js', '--timeout', '30000']),
                      ('workspace-typescript', ['YARN', 'workspace', 'example-typescript', 'test']),
                      ('workspace-react', ['YARN', 'workspace', 'example-react', 'test'])])
    else:
        steps.append(('jest', ['node', 'node_modules/jest/bin/jest.js', '--runInBand', '--coverage=false', '--watch=false']))
    return steps


def expand(command, row):
    if command[0] == 'YARN':
        return replay.manager(yarn_tool(row)) + command[1:]
    return [str(PEER_PATCH) if item == 'PEER_PATCH' else item for item in command]


def normalize(command, row):
    # The Linux collector has a different checkout directory from the runner.
    if command[:1] == ['node'] and len(command) >= 2:
        tool = yarn_tool(row)
        suffix = '/tools/node_modules/' + tool + '/bin/yarn.js'
        if command[1].replace('\\', '/').endswith(suffix):
            return ['YARN', *command[2:]]
    if command[:3] == ['git', 'apply', '--whitespace=nowarn'] and len(command) == 4:
        if command[3].replace('\\', '/').endswith('/baseline-repairs/react-testing-library.patch'):
            return [*command[:3], 'PEER_PATCH']
    return command


def peer_observation(root):
    script = '''const fs=require('node:fs'),{createRequire}=require('node:module');
const react=require.resolve('react/package.json');const dom=require.resolve('react-dom/package.json');
const provider=createRequire(dom).resolve('react/package.json');
const info=p=>JSON.parse(fs.readFileSync(p,'utf8'));
console.log(JSON.stringify({sameReactProvider:fs.realpathSync(react)===fs.realpathSync(provider),
  reactVersion:info(react).version, reactDomVersion:info(dom).version,
  reactDomPeerRange:info(dom).peerDependencies.react, providerVersion:info(provider).version}));'''
    return json.loads(subprocess.check_output(['node', '-e', script], cwd=root, text=True))


def warning_lines(log):
    return [line for line in log.read_text(errors='replace').splitlines()
            if re.search(r'warning|YN0002|YN0060|YN0086|incorrect peer|unmet peer', line, re.I)]


def verify_workspace_example(step, log, exit_code):
    """The upstream READMEs define intentional lint failures, not clean examples."""
    oracle = WORKSPACE_ORACLES[step]
    text = re.sub(r'\x1b\[[0-9;]*m', '', log.read_text(errors='replace'))
    findings = [list(pair) for pair in re.findall(r'(?m)^[ \t]*(\d+:\d+)[ \t]+error[ \t]+.*?[ \t]+([@a-z/-]+)[ \t]*$', text)]
    n = len(oracle['findings'])
    summary = f'{n} problem' + ('s' if n != 1 else '') + f' ({n} error' + ('s' if n != 1 else '') + ', 0 warnings)'
    require(exit_code == 1 and oracle['readme'] in text and findings == oracle['findings'] and summary in text,
            'WORKSPACE_EXPECTED_DIAGNOSTICS_MISMATCH')
    return {'kind': 'UPSTREAM_DOCUMENTED_NEGATIVE_CONTROL', 'expectedExitCode': 1, **oracle}


def execution_scope(row):
    if 'cell' in row:
        return {'kind': 'LINKED_NATIVE_CELL', 'cell': row['cell'], 'status': 'REQUIRES_SEPARATE_ACCEPTED_RECEIPT'}
    if row['mode'] == 'pnp':
        return {'kind': 'TOPOLOGY_REFUSAL_ONLY', 'status': 'NOT_RUN'}
    return {'kind': 'FROZEN_UPSTREAM_CHECKS', 'status': 'PASS'}


def validate(report, root, row):
    root = Path(root).resolve()
    expected = context(row)
    require(report.get('schema') == 1 and all(report.get(k) == v for k, v in expected.items()), 'MANAGER_RECEIPT_IDENTITY')
    require(report['platform'] == 'Linux' and report['architecture'] in ('x86_64', 'amd64', 'AMD64') and
            report['node'] == 'v' + COHORT['toolchain']['node'], 'MANAGER_NATIVE_TOOLCHAIN')
    require(HEX.fullmatch(report['sourceArchiveSha256']), 'MANAGER_ARCHIVE_IDENTITY')
    require(report.get('provenance', {}).keys() >= set(PROVENANCE), 'MANAGER_PROVENANCE_MISSING')
    validate_core(report['coreObservation'], row, expected)
    files = {}
    for item in report['files']:
        name = item['path']
        path = root / name
        require(not Path(name).is_absolute() and path.resolve().is_relative_to(root) and not path.is_symlink() and
                name not in files and path.is_file(), 'MANAGER_RECEIPT_PATH')
        require(replay.describe(path, root) == item, 'MANAGER_FILE_IDENTITY')
        files[name] = item
    if report['status'] in ('FAIL', 'BLOCKED'):
        return report['status']
    expected_status = 'PASS' if expected['authoritativeSupported'] else 'UNSUPPORTED'
    require(report['status'] == expected_status and report['execution'] == execution_scope(row), 'MANAGER_SCOPE_PROMOTION')
    require(report['lockAfterChecksSha256'] == expected['lockSha256'], 'MANAGER_LOCK_CHANGED')
    plan = command_plan(row)
    require(len(report['commands']) == len(plan), 'MANAGER_CHECK_COUNT')
    require(set(files) == {'logs/' + step + '.log' for step, _ in plan}, 'MANAGER_LOG_SET')
    for receipt, (step, command) in zip(report['commands'], plan):
        require(receipt.get('step') == step and normalize(receipt['command'], row) == command and
                receipt['log'] == files['logs/' + step + '.log'], 'MANAGER_COMMAND_MISMATCH')
        if step in WORKSPACE_ORACLES:
            expected_control = verify_workspace_example(step, root / receipt['log']['path'], receipt['exitCode'])
            require(receipt.get('negativeControl') == expected_control, 'MANAGER_NEGATIVE_CONTROL_MISMATCH')
        else:
            require(receipt['exitCode'] == 0, 'MANAGER_COMMAND_FAILED')
    if not plan:
        require(not report.get('installedDependencies') and not report.get('peerObservation'), 'FALSE_MANAGER_EXECUTION')
        return expected_status
    require((root / 'logs/version.log').read_text().strip() == row['version'], 'MANAGER_TOOL_VERSION')
    require(report['installWarnings'] == warning_lines(root / 'logs/install.log'), 'MANAGER_WARNING_MISMATCH')
    if row['kind'] == 'workspace':
        require(not any('Missing version in workspace' in warning for warning in report['installWarnings']), 'WORKSPACE_IGNORED')
        require(re.search(r'\b716 passing\b', (root / 'logs/mocha.log').read_text(errors='replace')), 'MANAGER_MOCHA_RESULT')
    for name, version in EXPECTED_PACKAGES[row['kind']].items():
        dep = report['installedDependencies'][name]
        require(dep['name'] == name and dep['version'] == version and HEX.fullmatch(dep['manifestSha256']), 'MANAGER_PACKAGE_IDENTITY')
    if row['kind'] == 'peer-resolution':
        require(report['prerequisite'] == replay.describe(PEER_PATCH, HERE), 'MANAGER_PATCH_IDENTITY')
        peers = report['peerObservation']
        require(peers['sameReactProvider'] is True and peers['reactVersion'] == peers['reactDomVersion'] ==
                peers['providerVersion'] == '19.0.0' and peers['reactDomPeerRange'], 'MANAGER_PEER_IDENTITY')
        jest = re.sub(r'\x1b\[[0-9;]*m', '', (root / 'logs/jest.log').read_text(errors='replace'))
        require(all(re.search(pattern, jest) for pattern in (
            r'Test Suites:\s+15 passed, 15 total', r'Tests:\s+3 skipped, 247 passed, 250 total',
            r'Snapshots:\s+11 passed, 11 total')), 'MANAGER_JEST_RESULT')
    return expected_status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--row', required=True, choices=[row['id'] for row in MATRIX['managerRows']])
    for name in ('source', 'core', 'scratch', 'output'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    row = next(row for row in MATRIX['managerRows'] if row['id'] == args.row)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    logs = out / 'logs'
    logs.mkdir()
    folder = args.scratch.resolve() / row['id']
    folder.parent.mkdir(parents=True, exist_ok=True)
    report = {'schema': 1, 'status': 'BLOCKED', 'row': row, 'commands': [],
              'platform': platform.system(), 'architecture': platform.machine(),
              'node': subprocess.check_output(['node', '--version'], text=True).strip(),
              'provenance': {key: os.environ.get(key) for key in PROVENANCE}}
    lock = None
    try:
        report.update(context(row))
        report['sourceArchiveSha256'] = replay.source_copy(args.source, report['sourceCommit'], folder)
        replay.patch_inputs(folder, report['inputs'])
        lock = folder / report['lock']
        require(replay.digest(lock) == report['lockSha256'], 'MANAGER_LOCK_CHANGED')
        report['coreObservation'] = observe_core(args.core.resolve(), folder, row)
        validate_core(report['coreObservation'], row, report)
        for step, command in command_plan(row):
            if step == 'prerequisite':
                report['prerequisite'] = replay.describe(PEER_PATCH, HERE)
            log = logs / (step + '.log')
            result = replay.invoke(expand(command, row), folder, log)
            report['commands'].append({'step': step, **result})
            if step == 'install':
                report['installWarnings'] = warning_lines(log)
            if step in WORKSPACE_ORACLES:
                oracle = WORKSPACE_ORACLES[step]
                require(replay.digest(folder / oracle['readme']) == oracle['sha256'], 'UPSTREAM_EXAMPLE_CHANGED')
                report['commands'][-1]['negativeControl'] = verify_workspace_example(step, log, result['exitCode'])
            elif result['exitCode'] != 0:
                report['status'] = 'BLOCKED' if step in ('version', 'install', 'prerequisite') else 'FAIL'
                raise ValueError('MANAGER_STEP_FAILED:' + step)
            if step == 'version':
                require(log.read_text().strip() == row['version'], 'MANAGER_TOOL_VERSION')
            if step == 'install':
                report['installedDependencies'] = replay.resolution_identities(folder)
                if row['kind'] == 'peer-resolution':
                    report['peerObservation'] = peer_observation(folder)
            require(replay.digest(lock) == report['lockSha256'], 'MANAGER_LOCK_CHANGED')
        report['execution'] = execution_scope(row)
        report['status'] = 'PASS' if report['authoritativeSupported'] else 'UNSUPPORTED'
    except Exception as exc:
        if report['status'] not in ('FAIL', 'BLOCKED'):
            report['status'] = 'BLOCKED'
        report['error'] = {'type': type(exc).__name__, 'message': str(exc)}
    finally:
        if lock and lock.is_file():
            report['lockAfterChecksSha256'] = replay.digest(lock)
        report['files'] = [replay.describe(path, out) for path in sorted(out.rglob('*')) if path.is_file()]
        if report['status'] in ('PASS', 'UNSUPPORTED'):
            try:
                validate(report, out, row)
            except Exception as exc:
                report['status'] = 'BLOCKED'
                report['error'] = {'type': type(exc).__name__, 'message': str(exc)}
        (out / 'receipt.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps({'row': row['id'], 'status': report['status'], 'error': report.get('error')}))
    return 0 if report['status'] in ('PASS', 'UNSUPPORTED') else 1


if __name__ == '__main__':
    sys.exit(main())
