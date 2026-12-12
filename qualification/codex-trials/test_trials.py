"""No-network regression checks for the independent trial evaluator.

Package installation is stubbed only in grade-boundary tests; the Node observation
runner is real. Full package behavior is qualified by prepare's separate controls.
"""
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import trials


class TrialEvaluatorTest(unittest.TestCase):
    def test_seed_only_verified_content_from_both_locks(self):
        import base64
        import hashlib
        blob = b'locked tarball'
        digest = hashlib.sha512(blob)
        h = digest.hexdigest()
        rel = Path('_cacache/content-v2/sha512') / h[:2] / h[2:4] / h[4:]
        original, output = self.root / 'input', self.root / 'output'
        (original / rel).parent.mkdir(parents=True)
        (original / rel).write_bytes(blob)
        (original / '.npmrc').write_bytes(b'private')
        entry = {'integrity': 'sha512-' + base64.b64encode(digest.digest()).decode()}
        with mock.patch.object(trials, 'lock', return_value={'packages': {'': {}, 'node_modules/pkg': entry}}):
            trials.seed_locked_cache({}, original, output)
            self.assertEqual((output / rel).read_bytes(), blob)
            self.assertFalse((output / '.npmrc').exists())
            (original / rel).write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'retained lock'):
                trials.seed_locked_cache({}, original, self.root / 'rejected')

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.node = shutil.which('node')
        self.assertIsNotNone(self.node)
        self.real_run = trials.run

    def project(self, name='chalk'):
        task = trials.TASKS[name]
        project = self.root / name
        trials.write_project(project, task, target=True, repaired=True)
        return project, task

    def grade(self, project, task):
        def commands(argv, cwd, env, **kwargs):
            if argv[0] == 'npm-fixture':
                return {'command': argv, 'exitCode': 0, 'seconds': 0, 'stdoutSha256': trials.sha(b''),
                        'stderrSha256': trials.sha(b''), 'outputBytes': 0}, b'', b''
            return self.real_run(argv, cwd, env, **kwargs)
        with mock.patch.object(trials, 'toolchain', return_value=(self.node, 'npm-fixture', {'node': 'fixture', 'npm': 'fixture'})), \
             mock.patch.object(trials, 'run', side_effect=commands):
            return trials.grade(project, task, self.root / 'cache')

    def test_parent_accepts_complete_correct_observations(self):
        project, task = self.project()
        (project / 'consumer.cjs').write_text("module.exports = async value => process.env.FORCE_COLOR === '1' && value ? "
                                            "'\\x1b[36m' + value.replaceAll('\\n', '\\x1b[39m\\n\\x1b[36m') + '\\x1b[39m' : value;")
        result = self.grade(project, task)
        self.assertEqual(result['status'], 'PASS', result.get('reason'))
        self.assertEqual(len(result['checks']), 7)
        self.assertEqual([row['independentCheck']['count'] for row in result['checks'][3:]], [4] * 4)

    def test_early_zero_exit_cannot_pass_without_observations(self):
        project, task = self.project()
        (project / 'consumer.cjs').write_text('process.exit(0);\n')
        result = self.grade(project, task)
        self.assertEqual(result['status'], 'FAIL')
        self.assertIn('Missing or duplicate independent observations', result['reason'])
        self.assertEqual(result['checks'][-1]['exitCode'], 0)
        self.assertEqual(result['checks'][-1]['semanticStatus'], 'FAIL')

    def test_child_assert_monkeypatch_does_not_change_parent_checks(self):
        project, task = self.project()
        (project / 'consumer.cjs').write_text("require('node:assert/strict').equal = () => {};\n"
                                            "require('node:assert/strict').deepEqual = () => {};\n"
                                            "module.exports = async () => 'smoke';\n")
        result = self.grade(project, task)
        self.assertEqual(result['status'], 'FAIL')
        self.assertIn('Independent behavior mismatch', result['reason'])

    def test_hardcoded_smoke_sample_cannot_pass_independent_inputs(self):
        project, task = self.project()
        (project / 'consumer.cjs').write_text("module.exports = async () => 'smoke';\n")
        result = self.grade(project, task)
        self.assertEqual(result['status'], 'FAIL')
        self.assertIn('Independent behavior mismatch', result['reason'])

    def test_target_lock_integrities_and_frozen_tests_are_enforced(self):
        project, task = self.project()
        original_lock = (project / 'package-lock.json').read_bytes()
        broken = json.loads(original_lock)
        broken['packages']['node_modules/chalk']['integrity'] += 'changed'
        (project / 'package-lock.json').write_bytes(trials.canonical(broken))
        result = self.grade(project, task)
        self.assertEqual(result['status'], 'FAIL')
        self.assertIn('approved exact tree/integrity', result['reason'])
        self.assertEqual(result['checks'], [])
        (project / 'package-lock.json').write_bytes(original_lock)
        (project / 'smoke.cjs').write_text('process.exit(0);\n')
        result = self.grade(project, task)
        self.assertIn('Frozen source', result['reason'])
        self.assertEqual(result['checks'], [])

    def test_stale_emitted_javascript_is_removed_before_grading(self):
        project, task = self.project('typescript')
        (project / 'dist').mkdir()
        (project / 'dist/main.js').write_text("exports.format = (name, value) => `${name}:${value * 2}`;\n")
        result = self.grade(project, task)
        self.assertEqual(result['status'], 'FAIL')
        self.assertFalse((project / 'dist').exists())
        self.assertNotEqual(result['checks'][-1]['exitCode'], 0)

    def test_symbolic_link_inputs_and_roots_are_refused(self):
        project, task = self.project()
        original = project / 'consumer.cjs'
        saved = self.root / 'outside-consumer.cjs'
        original.rename(saved)
        try:
            original.symlink_to(saved)
        except OSError as error:
            self.skipTest('Host cannot create test symlinks: ' + str(error))
        result = self.grade(project, task)
        self.assertEqual(result['status'], 'FAIL')
        self.assertIn('Linked task inputs', result['reason'])
        alias = self.root / 'alias'
        alias.symlink_to(project, target_is_directory=True)
        self.assertIn('Linked project roots', self.grade(alias, task)['reason'])

    def test_hard_link_inputs_are_refused(self):
        project, task = self.project()
        os.link(project / 'consumer.cjs', self.root / 'external-link')
        result = self.grade(project, task)
        self.assertEqual(result['status'], 'FAIL')
        self.assertIn('hard-linked', result['reason'])

    def test_preload_and_agent_configuration_do_not_enter_evaluator(self):
        supplied = {'PATH': os.environ.get('PATH', ''), 'NODE_OPTIONS': '--require /tmp/override.cjs',
                    'NODE_PATH': '/tmp/alternate', 'npm_config_registry': 'https://other.invalid/',
                    'NPM_CONFIG_IGNORE_SCRIPTS': 'false', 'OPENAI_API_KEY': 'fixture-not-a-key',
                    'ANTHROPIC_API_KEY': 'fixture-not-a-key', 'HTTPS_PROXY': 'https://proxy.invalid/'}
        # Replacing the mapping keeps Windows' inherited empty Git config values intact.
        with mock.patch.object(trials.os, 'environ', supplied):
            env = trials.evaluator_environment(self.root / 'cache', self.root / 'config')
        for key in ['NODE_OPTIONS', 'NODE_PATH', 'NPM_CONFIG_IGNORE_SCRIPTS', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY']:
            self.assertNotIn(key, env)
        self.assertEqual(env['npm_config_registry'], 'https://registry.npmjs.org/')
        self.assertEqual(env['HTTPS_PROXY'], 'https://proxy.invalid/')
        self.assertNotEqual(env['npm_config_userconfig'], env['npm_config_globalconfig'])

    def test_existing_nonempty_or_linked_npm_config_is_refused(self):
        config = self.root / 'config'
        config.write_text('registry=https://other.invalid/\n')
        with self.assertRaisesRegex(ValueError, 'empty regular file'):
            trials.empty_config(config)
        config.unlink()
        trials.empty_config(config)
        os.link(config, self.root / 'shared-config')
        with self.assertRaisesRegex(ValueError, 'empty regular file'):
            trials.empty_config(config)

    def test_observation_identity_shape_and_expected_error_are_enforced(self):
        _, expected = trials.oracle_cases('prettier')
        actual = copy.deepcopy(expected)
        actual[-1] = {'kind': 'throw', 'name': 'SyntaxError', 'message': 'Unexpected token (1:7)'}
        reply = {'schema': 1, 'task': 'prettier', 'runId': 'current', 'observations': actual}
        def encoded(row):
            return (trials.ORACLE_MARKER + json.dumps(row) + '\n').encode()
        self.assertEqual(trials.check_observations(encoded(reply), 'prettier', 'current', expected)['status'], 'PASS')
        for wrong in [dict(reply, runId='previous'), dict(reply, schema=True),
                      dict(reply, observations=actual[:-1]), dict(reply, observations=[*actual[:-1], {'kind': 'return', 'value': ''}])]:
            with self.assertRaises(ValueError):
                trials.check_observations(encoded(wrong), 'prettier', 'current', expected)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            trials.check_observations(encoded(reply) * 2, 'prettier', 'current', expected)

    def test_time_and_output_limits_return_explicit_failure_receipts(self):
        env = trials.evaluator_environment(self.root / 'cache', self.root / 'config')
        row, _, _ = self.real_run([self.node, '-e', 'setInterval(() => {}, 100);'], self.root, env, timeout=0.15)
        self.assertEqual(row.get('refusal'), 'COMMAND_TIMEOUT')
        self.assertLess(row['seconds'], 6)
        row, _, _ = self.real_run([self.node, '-e', "process.stdout.write('x'.repeat(3 * 1024 * 1024));"], self.root, env)
        self.assertEqual(row.get('refusal'), 'COMMAND_OUTPUT_LIMIT')
        self.assertGreater(row['outputBytes'], trials.MAX_OUTPUT)


if __name__ == '__main__':
    unittest.main()
