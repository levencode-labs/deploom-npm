"""Adversarial receipt admission tests; synthetic inputs never qualify a native run."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import managers as m


class ManagerAdmission(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / 'logs').mkdir()

    def make(self, name='yarn-berry-peer'):
        self.row = next(row for row in m.MATRIX['managerRows'] if row['id'] == name)
        expected = m.context(self.row)
        scope = m.execution_scope(self.row)
        supported = expected['authoritativeSupported']
        manager = self.row['manager']
        mode = self.row['mode']
        family = 'yarn-berry' if manager == 'yarn' else manager
        profile = {'manager': manager, 'family': family, 'declaredVersion': self.row['version'],
                   'nodeLinker': 'pnp' if mode == 'pnp' else 'node-modules',
                   'authoritativeSupported': supported, 'unsupportedCode': expected['refusalCode'] or '',
                   'lockfileName': expected['lock'], 'key': 'b' * 64}
        self.report = {**expected, 'schema': 1, 'platform': 'Linux', 'architecture': 'x86_64',
                       'node': 'v' + m.COHORT['toolchain']['node'], 'sourceArchiveSha256': 'a' * 64,
                       'provenance': {key: None for key in m.PROVENANCE},
                       'status': 'PASS' if supported else 'UNSUPPORTED', 'execution': scope,
                       'coreObservation': {'profile': profile, 'refusalCode': expected['refusalCode'],
                            'requireSupported': True, 'topologyKey': 'f' * 64, 'lockfile': expected['lock'],
                            'workspaceManifests': ['package.json', 'examples/react/package.json', 'examples/typescript/package.json']},
                       'lockAfterChecksSha256': expected['lockSha256'], 'commands': [], 'files': []}
        plan = m.command_plan(self.row)
        if not plan:
            return
        self.report['installWarnings'] = ['YN0086: peer warnings']
        self.report['installedDependencies'] = {package: {'name': package, 'version': version, 'manifestSha256': 'd' * 64}
                                                 for package, version in m.EXPECTED_PACKAGES[self.row['kind']].items()}
        if self.row['kind'] == 'peer-resolution':
            self.report['prerequisite'] = m.replay.describe(m.PEER_PATCH, m.HERE)
            self.report['peerObservation'] = {'sameReactProvider': True, 'reactVersion': '19.0.0',
                'reactDomVersion': '19.0.0', 'providerVersion': '19.0.0', 'reactDomPeerRange': '^19.0.0'}
        sample = {'version': self.row['version'] + '\n', 'install': 'YN0086: peer warnings\n',
                  'jest': 'Test Suites: 15 passed, 15 total\nTests: 3 skipped, 247 passed, 250 total\nSnapshots: 11 passed, 11 total\n',
                  'mocha': '716 passing (7s)\n',
                  'workspace-typescript': ('examples/typescript/README.md\n'
                     '   6:22  error  Wrapper  @typescript-eslint/no-wrapper-object-types\n'
                     '  10:13  error  Any  @typescript-eslint/no-explicit-any\n✖ 2 problems (2 errors, 0 warnings)\n'),
                  'workspace-react': ('examples/react/README.md\n'
                     '  4:16  error  Missing props  react/prop-types\n✖ 1 problem (1 error, 0 warnings)\n')}
        for step, command in plan:
            path = self.root / 'logs' / (step + '.log')
            path.write_text(sample.get(step, 'synthetic check log\n'))
            log = m.replay.describe(path, self.root)
            self.report['files'].append(log)
            actual = ['node', '/runner/tools/node_modules/yarn4/bin/yarn.js', *command[1:]] if command[0] == 'YARN' else command
            if command[-1] == 'PEER_PATCH':
                actual = [*command[:-1], '/runner/baseline-repairs/react-testing-library.patch']
            receipt = {'step': step, 'command': actual, 'exitCode': 0, 'log': log}
            if step in m.WORKSPACE_ORACLES:
                receipt.update(exitCode=1, negativeControl=m.verify_workspace_example(step, path, 1))
            self.report['commands'].append(receipt)

    def validate(self):
        return m.validate(self.report, self.root, self.row)

    def test_peer_receipt_rejects_wrong_react_provider_or_version(self):
        self.make()
        self.assertEqual(self.validate(), 'PASS')
        self.report['peerObservation']['sameReactProvider'] = False
        self.assertRaisesRegex(ValueError, 'PEER_IDENTITY', self.validate)
        self.report['peerObservation']['sameReactProvider'] = True
        self.report['installedDependencies']['react-dom']['version'] = '19.0.1'
        self.assertRaisesRegex(ValueError, 'PACKAGE_IDENTITY', self.validate)

    def test_wrong_scope_or_digest_cannot_qualify(self):
        self.make()
        baseline = copy.deepcopy(self.report)
        for key in ['coreSource', 'matrixSha256', 'runnerSha256', 'toolsLockSha256', 'sourceCommit', 'acquisitionSha256']:
            self.report = copy.deepcopy(baseline)
            self.report[key] = '0' * 64
            self.assertRaisesRegex(ValueError, 'RECEIPT_IDENTITY', self.validate)
        self.report = baseline
        self.report['lockAfterChecksSha256'] = '0' * 64
        self.assertRaisesRegex(ValueError, 'LOCK_CHANGED', self.validate)

    def test_pnp_refusal_cannot_be_relabelled_as_execution(self):
        self.make('yarn-pnp-peer')
        self.assertEqual(self.validate(), 'UNSUPPORTED')
        self.report['status'] = 'PASS'
        self.assertRaisesRegex(ValueError, 'SCOPE_PROMOTION', self.validate)
        self.report['status'] = 'UNSUPPORTED'
        self.report['execution']['status'] = 'PASS'
        self.assertRaisesRegex(ValueError, 'SCOPE_PROMOTION', self.validate)

    def test_pnpm_refusal_and_real_receiving_cell_are_independent(self):
        self.make('pnpm-peer')
        self.assertEqual(self.validate(), 'UNSUPPORTED')
        self.assertEqual(self.report['execution']['cell'], 'R01-linux')
        self.report['coreObservation']['refusalCode'] = None
        self.assertRaisesRegex(ValueError, 'REFUSAL_MISMATCH', self.validate)

    def test_workspace_diagnostics_are_exact_upstream_negative_controls(self):
        self.make('yarn-berry-workspace')
        self.assertEqual(self.validate(), 'PASS')
        self.report['commands'][-1]['exitCode'] = 0
        self.assertRaisesRegex(ValueError, 'EXPECTED_DIAGNOSTICS', self.validate)
        self.report['commands'][-1]['exitCode'] = 1
        path = self.root / 'logs/workspace-react.log'
        path.write_text(path.read_text().replace('4:16', '4:17'))
        log = m.replay.describe(path, self.root)
        self.report['files'][-1] = log
        self.report['commands'][-1]['log'] = log
        self.assertRaisesRegex(ValueError, 'EXPECTED_DIAGNOSTICS', self.validate)

    def test_ignored_workspace_or_skipped_command_is_rejected(self):
        self.make('yarn-berry-workspace')
        self.report['coreObservation']['workspaceManifests'] = ['package.json']
        self.assertRaisesRegex(ValueError, 'WORKSPACE_MEMBERS', self.validate)
        self.make('yarn-berry-workspace')
        self.report['commands'].pop(1)
        self.assertRaisesRegex(ValueError, 'CHECK_COUNT', self.validate)

    def test_relabelled_command_or_promoted_failure_is_rejected(self):
        self.make()
        self.report['commands'][-1]['command'].append('--forceExit')
        self.assertRaisesRegex(ValueError, 'COMMAND_MISMATCH', self.validate)
        self.report['commands'][-1]['command'].pop()
        self.report['commands'][-1]['exitCode'] = 1
        self.assertRaisesRegex(ValueError, 'COMMAND_FAILED', self.validate)

    def test_peer_warning_erasure_and_log_tampering_are_rejected(self):
        self.make()
        self.report['installWarnings'] = []
        self.assertRaisesRegex(ValueError, 'WARNING_MISMATCH', self.validate)
        (self.root / 'logs/install.log').write_text('changed')
        self.assertRaisesRegex(ValueError, 'FILE_IDENTITY', self.validate)

    def test_partial_upstream_suite_cannot_replace_full_behavior(self):
        self.make()
        path = self.root / 'logs/jest.log'
        path.write_text('Tests: 1 passed, 1 total\n')
        log = m.replay.describe(path, self.root)
        self.report['files'][-1] = log
        self.report['commands'][-1]['log'] = log
        self.assertRaisesRegex(ValueError, 'JEST_RESULT', self.validate)

    def test_no_profile_cartesian_product_or_unfrozen_row(self):
        rows = m.MATRIX['managerRows']
        self.assertEqual(len(rows), 10)
        self.assertEqual({row['mode'] for row in rows}, {'node-modules', 'classic-node-modules', 'berry-node-modules', 'pnp'})
        self.assertRaisesRegex(ValueError, 'UNDECLARED_MANAGER_ROW', m.context, {**rows[0], 'version': '0.0.0'})


if __name__ == '__main__':
    unittest.main()
