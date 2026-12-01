"""Offline controls for runtime binding and fail-closed external execution.

Actual mount/process isolation is exercised separately by docker_probe.py in CI.
No test invokes a real Codex binary, retrieves a key or contacts a model.
"""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest
from unittest import mock

import docker_probe
import docker_runner as runner
import trials
import usage


class DockerRunnerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        runtime, self.binding, sealed = docker_probe.fake_runtime(self.root)
        self.config = {'schema': 1, 'image': 'sha256:' + '3' * 64, 'runtimeRoot': str(runtime),
                       'runtimeManifestSha256': sealed, 'reasoningEffort': 'medium'}
        self.runtime = runtime

    def state(self):
        prepared = self.root / 'prepared'
        prepared.mkdir()
        assignments = []
        for repeat in (1, 2):
            for arm in (trials.MANIFEST['arms'] if repeat == 1 else list(reversed(trials.MANIFEST['arms']))):
                identifier = f'chalk-r{repeat}-{arm}'
                path = prepared / 'workspaces' / identifier
                trials.write_project(path, trials.TASKS['chalk'])
                assignments.append({'id': identifier, 'task': 'chalk', 'repeat': repeat, 'arm': arm, 'status': 'NOT_RUN',
                                    'source': trials.inventory(path), 'promptSha256': usage.digest(trials.prompt(trials.TASKS['chalk']).encode())})
        (prepared / 'package-cache/chalk').mkdir(parents=True)
        plan = {**trials.MANIFEST, 'tasks': [trials.TASKS['chalk']], 'status': 'PREPARED_NO_MODEL_RUNS',
                'modelCalls': 0, 'assignments': assignments}
        runner.write_new(prepared / 'plan.json', plan)
        config_path = self.root / 'usage.json'
        runner.write_new(config_path, docker_probe.ledger_configuration(self.binding))
        ledger = self.root / 'ledger'
        current = usage.init(prepared / 'plan.json', config_path, ledger)
        image = {'id': self.config['image'], 'os': 'linux', 'architecture': 'amd64', 'role': 'synthetic'}
        runner.write_new(ledger / 'executor-registration.json', {
            'configuration': self.config, 'synthetic': True, 'planSha256': current['planSha256'],
            'ledgerConfigurationSha256': current['configurationSha256'], 'image': image, 'toolchain': trials.MANIFEST['toolchain']})
        return prepared, ledger, image

    def native(self):
        return b'\n'.join(json.dumps(value).encode() for value in (
            {'type': 'thread.started', 'thread_id': 'synthetic-native-thread'}, {'type': 'turn.started'},
            {'type': 'turn.completed', 'usage': {'input_tokens': 10, 'cached_input_tokens': 0, 'output_tokens': 5}})) + b'\n'

    def test_absent_docker_has_no_host_fallback(self):
        with mock.patch.object(runner.shutil, 'which', return_value=None), self.assertRaisesRegex(ValueError, 'never a fallback'):
            runner.Docker(self.config)

    def test_floating_tags_are_not_execution_identities(self):
        for image in ('node:latest', 'node:24.18.0', 'sha256:abc'):
            with self.subTest(image=image), mock.patch.object(runner.shutil, 'which', return_value='docker'), self.assertRaisesRegex(ValueError, 'content-addressed'):
                runner.Docker(dict(self.config, image=image))

    def test_root_host_does_not_get_world_writable_task_copies(self):
        with mock.patch.object(runner.shutil, 'which', return_value='docker'):
            docker = runner.Docker(self.config)
        with mock.patch.object(runner.os, 'getuid', return_value=0, create=True), mock.patch.object(docker, 'control') as control:
            with self.assertRaisesRegex(ValueError, 'non-root host user'):
                docker.execute(['/usr/local/bin/node', '--version'])
            control.assert_not_called()

    def test_docker_does_not_start_if_inspection_disagrees_with_native_boundary(self):
        policy = self.root / 'sandbox-policy'
        policy.mkdir()
        seccomp = {'defaultAction': 'SCMP_ACT_ERRNO'}
        (policy / 'seccomp.json').write_bytes(json.dumps(seccomp).encode())
        (policy / 'apparmor.profile').write_bytes(b'test policy')
        host = {'ReadonlyRootfs': True, 'Privileged': False, 'CapAdd': None, 'CapDrop': ['ALL'],
                'SecurityOpt': ['no-new-privileges', 'apparmor=' + runner.NATIVE_APPARMOR,
                                'seccomp=' + json.dumps(seccomp)],
                'NetworkMode': 'none', 'PidMode': '', 'IpcMode': 'private',
                'PidsLimit': 128, 'Memory': 2 * 1024**3, 'NanoCpus': 2 * 10**9}
        state = {'HostConfig': host, 'Config': {'User': '1001:1001'},
                 'AppArmorProfile': runner.NATIVE_APPARMOR, 'Mounts': []}
        mismatches = [('HostConfig', 'CapDrop', []), ('HostConfig', 'NanoCpus', 0),
                      ('HostConfig', 'SecurityOpt', host['SecurityOpt'][1:]),
                      ('HostConfig', 'SecurityOpt', host['SecurityOpt'][:2] + ['seccomp={}']),
                      ('Config', 'User', '0:0'), (None, 'AppArmorProfile', 'docker-default')]
        with (mock.patch.object(runner.shutil, 'which', return_value='docker'),
              mock.patch.object(runner.platform, 'system', return_value='Linux'),
              mock.patch.object(runner.platform, 'machine', return_value='x86_64'),
              mock.patch.object(runner.os, 'getuid', return_value=1001, create=True),
              mock.patch.object(runner.os, 'getgid', return_value=1001, create=True),
              mock.patch.object(runner, 'NATIVE_POLICY', policy),
              mock.patch.object(runner.subprocess, 'Popen') as start):
            docker = runner.Docker(self.config)
            for section, key, wrong in mismatches:
                with self.subTest(section=section, key=key, wrong=wrong):
                    inspected = copy.deepcopy(state)
                    (inspected[section] if section else inspected)[key] = wrong
                    result = mock.Mock(stdout=json.dumps([inspected]).encode())
                    with (mock.patch.object(docker, 'control', side_effect=[None, result]) as control,
                          mock.patch.object(docker, 'remove', return_value={'status': 'PASS'}) as remove,
                          self.assertRaisesRegex(ValueError, 'Docker did not apply')):
                        docker.execute([runner.BINARIES['codex'], 'sandbox'], native_sandbox=True)
                    self.assertIn('seccomp=' + str(policy / 'seccomp.json'), control.call_args_list[0].args[0])
                    remove.assert_called_once()
            start.assert_not_called()

    def test_runtime_accepts_only_the_sealed_tree_and_exact_artifacts(self):
        root, receipt = runner.verify_runtime(self.config, self.binding)
        artifact = root / receipt['artifacts']['npmArchiveSha256']
        artifact.write_bytes(artifact.read_bytes() + b'changed')
        with self.assertRaisesRegex(ValueError, 'tree changed'):
            runner.verify_runtime(self.config, self.binding)

    def test_skill_identity_is_the_official_inventory_not_an_archive_hash(self):
        contract = runner.skill_contract(self.runtime / 'skill')
        manifest = runner.read_json(self.runtime / runner.RUNTIME_MANIFEST)
        self.assertEqual(contract['bundleSha256'], self.binding['skillBundleSha256'])
        self.assertNotIn('skillBundleSha256', manifest['artifacts'])
        self.assertNotEqual(contract['bundleSha256'], runner.digest(self.runtime / 'skill/SKILL.md'))
        (self.runtime / 'skill/.deploom-skill-install.json').write_text('{}')
        self.assertEqual(runner.skill_contract(self.runtime / 'skill'), contract)
        (self.runtime / 'skill/SKILL.md').write_text('tampered')
        with self.assertRaises(ValueError):
            runner.skill_contract(self.runtime / 'skill')

    def test_unfilled_runtime_template_fails_before_docker_or_keys(self):
        with self.assertRaisesRegex(ValueError, 'Fill the absolute'):
            runner.verify_runtime({'runtimeRoot': None, 'runtimeManifestSha256': None}, self.binding)

    def test_materialization_flattens_only_links_within_the_reviewed_root(self):
        source = self.root / 'linked-source'
        source.mkdir()
        (source / 'python3').write_text('reviewed executable')
        try:
            (source / 'python').symlink_to('python3')
        except OSError as error:
            self.skipTest('Host cannot create test symlinks: ' + str(error))
        destination = self.root / 'materialized'
        receipt = runner.materialize_runtime(source, destination, self.root / 'materialization.json')
        self.assertEqual(receipt['status'], 'PASS')
        self.assertEqual(receipt['materializedLinks'], {'python': 'python3'})
        self.assertFalse((destination / 'python').is_symlink())
        self.assertEqual((destination / 'python').read_bytes(), (source / 'python3').read_bytes())
        self.assertEqual((destination / 'python').stat().st_nlink, 1)

    def test_materialization_refuses_an_external_link_and_retains_failure(self):
        source = self.root / 'escaping-source'
        source.mkdir()
        outside = self.root / 'outside'
        outside.write_text('must not copy')
        try:
            (source / 'escape').symlink_to(outside)
        except OSError as error:
            self.skipTest('Host cannot create test symlinks: ' + str(error))
        with self.assertRaisesRegex(ValueError, 'escapes'):
            runner.materialize_runtime(source, self.root / 'refused', self.root / 'refusal.json')
        self.assertEqual(runner.read_json(self.root / 'refusal.json')['status'], 'FAIL')
        self.assertFalse((self.root / 'refused/escape').exists())

    def test_runtime_rejects_unregistered_files_or_commit_bindings(self):
        with self.assertRaisesRegex(ValueError, 'ledger registration'):
            runner.verify_runtime(self.config, dict(self.binding, coreCommit='f' * 40))
        (self.runtime / 'unregistered').write_text('extra')
        with self.assertRaisesRegex(ValueError, 'tree changed'):
            runner.verify_runtime(self.config, self.binding)

    def test_linked_inputs_are_not_followed(self):
        target = self.root / 'target'
        target.write_text('fixture')
        os.link(target, self.runtime / 'shared')
        with self.assertRaisesRegex(ValueError, 'unshared regular'):
            runner.inventory(self.runtime)

    def test_path_escape_and_nonportable_names_are_rejected(self):
        for path in ('../outside', '/absolute', 'x/../../outside', 'x\\outside', 'x//y', './x'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                runner.relative(path)

    def test_host_environment_does_not_forward_credentials_or_preloads(self):
        with mock.patch.dict(os.environ, {'PATH': 'fixture', 'OPENAI_API_KEY': 'synthetic-not-a-key',
                                         'CODEX_API_KEY': 'synthetic-not-a-key', 'NODE_OPTIONS': '--require hostile',
                                         'HTTPS_PROXY': 'https://user:fixture@invalid', 'DOCKER_HOST': 'tcp://untrusted'}, clear=True):
            self.assertEqual(runner.host_environment(), {'PATH': 'fixture'})

    def test_no_model_auth_and_missing_explicit_execution_are_rejected_first(self):
        for options in ({}, {'paid': True, 'synthetic': True}, {'synthetic': True, 'auth_file': self.root / 'do-not-read'}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                runner.attempt(self.root / 'absent', self.root / 'absent', 'none', self.root / 'out', **options)

    def test_registration_rejects_production_image_as_synthetic(self):
        with mock.patch.object(runner.shutil, 'which', return_value='docker'):
            docker = runner.Docker(self.config)
        responses = [subprocess.CompletedProcess([], 0, json.dumps([{'Endpoints': {'docker': {'Host': 'unix:///var/run/docker.sock'}}}]).encode(), b''),
                     subprocess.CompletedProcess([], 0, json.dumps([{'Id': self.config['image'], 'Os': 'linux', 'Architecture': 'amd64',
                                                                    'Config': {'Labels': {'org.deploom.codex-trials': 'production'}}}]).encode(), b'')]
        with mock.patch.object(docker, 'control', side_effect=responses), self.assertRaisesRegex(ValueError, 'roles'):
            docker.inspect_image(True)

    def test_baseline_config_contains_no_deploom_server(self):
        runtime = runner.read_json(self.runtime / runner.RUNTIME_MANIFEST)
        baseline = runner.container_config('fixed-model', 'medium')
        enabled = runner.container_config('fixed-model', 'medium', runtime)
        self.assertNotIn('deploom', baseline)
        self.assertTrue(enabled.startswith(baseline))
        self.assertIn('[mcp_servers.deploom]', enabled)
        env = tomllib.loads(enabled)['mcp_servers']['deploom']['env']
        self.assertEqual(env['DEPLOOM_MCP_LOCAL_CACHE_ONLY'], '1')
        self.assertEqual(env['DEPLOOM_MCP_MIGRATION_OFFLINE'], '1')
        self.assertEqual(env['DEPLOOM_MCP_RECORDS_DIR'], '/deploom/records')
        self.assertEqual(env['DEPLOOM_MCP_OSV_DIR'], '/deploom/osv')
        self.assertTrue(env['PATH'].startswith('/deploom:'))

    def test_dedicated_auth_cannot_be_aliased_into_mounted_inputs(self):
        prepared = self.root / 'prepared'
        prepared.mkdir()
        sibling = self.root / 'sibling'
        sibling.mkdir()
        for protected in (prepared, self.runtime):
            candidate = protected / 'auth-fixture.json'
            candidate.write_bytes(runner.SYNTHETIC_AUTH)
            with self.assertRaisesRegex(ValueError, 'must be separate'):
                runner.dedicated_auth_file(sibling / '..' / protected.name / candidate.name,
                                           prepared, self.runtime)
        separate = sibling / 'auth-fixture.json'
        separate.write_bytes(runner.SYNTHETIC_AUTH)
        separate.chmod(0o600)
        self.assertEqual(runner.dedicated_auth_file(separate, prepared, self.runtime), separate.resolve())

    def test_paid_exec_selects_the_qualified_profile_without_legacy_overrides(self):
        native = tomllib.loads(runner.permissions_config())
        paid = tomllib.loads(runner.container_config('fixed-model', 'medium'))
        profile = native['default_permissions']
        self.assertEqual(paid['default_permissions'], profile)
        self.assertEqual(paid['permissions'], native['permissions'])
        self.assertEqual(paid['approval_policy'], 'never')
        self.assertEqual(native['permissions'][profile], {
            'extends': ':workspace', 'workspace_roots': {'/workspace': True, '/cache': True},
            'filesystem': {'/codex/auth.json': 'deny'}, 'network': {'enabled': False}})
        argv = runner.exec_command()
        self.assertIn('--strict-config', argv)
        self.assertEqual(argv[argv.index('-c') + 1], 'default_permissions=' + json.dumps(profile))
        self.assertNotIn('--sandbox', argv)  # 0.165.0 would force legacy policy selection.
        self.assertNotIn('--add-dir', argv)
        self.assertNotIn('--dangerously-bypass-approvals-and-sandbox', argv)

    def test_production_probe_supplies_standalone_profile_and_readonly_config_without_auth(self):
        calls = []
        def execute(argv, **kwargs):
            calls.append(argv)
            self.assertEqual(kwargs.get('network', 'none'), 'none')
            self.assertNotIn('inputs', kwargs)  # No prompt can reach a model.
            mounts = {target: (Path(source), readonly) for source, target, readonly in kwargs.get('mounts', ())}
            row = {'command': argv, 'exitCode': 0, 'cleanup': {'status': 'PASS'}}
            if '--help' in argv:
                self.assertNotIn('/codex/auth.json', mounts)
                self.assertFalse(kwargs.get('native_sandbox', False))
                return row, b'Usage: codex fixture', b''
            self.assertTrue(kwargs.get('native_sandbox'))
            auth_fixture, readonly = mounts['/codex/auth.json']
            self.assertTrue(readonly)
            self.assertTrue(auth_fixture.is_relative_to(self.root))
            self.assertEqual(auth_fixture.read_bytes(), runner.SYNTHETIC_AUTH)
            if argv[1:] == ['login', 'status']:
                return row, b'', b'API key configured'
            if argv[0] == runner.BINARIES['node']:
                self.assertIn('deploom-codex-native-v1 (enforce)', argv[-1])
                (mounts['/inner-denied'][0] / 'outer-control').write_bytes(b'allowed')
                for name in ('.git', '.agents', '.codex', '.aws'):
                    self.assertIn(f'/workspace/{name}/outer-control', argv[-1])
                    (mounts['/workspace'][0] / name / 'outer-control').write_bytes(b'allowed')
                return row, b'', b''
            # Reproduce the retained 0.165.0 parsing failure unless the
            # standalone subcommand receives its own required argument.
            if argv[1] != 'sandbox' or '--permission-profile' not in argv:
                return dict(row, exitCode=2), b'', b'--permission-profile <NAME> is required'
            profile = argv[argv.index('--permission-profile') + 1]
            self.assertIn('--include-managed-config', argv)
            settings, readonly = mounts['/codex/config.toml']
            self.assertTrue(readonly)
            parsed = tomllib.loads(settings.read_text())
            self.assertEqual(parsed['default_permissions'], profile)
            self.assertEqual(parsed['permissions'][profile]['extends'], ':workspace')
            self.assertEqual(parsed['permissions'][profile]['workspace_roots'], {'/workspace': True, '/cache': True})
            self.assertEqual(parsed['permissions'][profile]['network'], {'enabled': False})
            self.assertEqual(parsed['permissions'][profile]['filesystem'], {'/codex/auth.json': 'deny'})
            self.assertNotIn('model', parsed)
            for path in ('/workspace', '/cache'):
                (mounts[path][0] / 'native-ok').write_text('ok')
            for name in ('.git', '.agents', '.codex', '.aws'):
                self.assertIn(f'/workspace/{name}/outer-control', argv[-1])
                self.assertIn(f'/cache/{name}', argv[-1])
                self.assertFalse((mounts['/cache'][0] / name).exists())
            self.assertIn('native-must-refuse', argv[-1])
            if tamper:
                target, file = tamper
                changed = mounts[target][0] / file
                changed.parent.mkdir(exist_ok=True)
                changed.write_bytes(b'bad')
            observed = {'workspaceWrite': True, 'cacheWrite': True, 'outsideWriteRefused': True,
                        'protectedWritesRefused': [True, True, True, True],
                        'missingProtectedWritesRefused': [True, True, True, True], 'authReadRefused': not auth_exposed}
            return row, json.dumps(observed).encode(), b''
        docker = mock.Mock()
        docker.execute.side_effect = execute
        tamper = None
        auth_exposed = False
        with (mock.patch.object(runner, 'skill_discovery', return_value={'status': 'FIXTURE_NO_MODEL'}),
              mock.patch.object(runner, 'native_mount_scope', return_value={'status': 'FIXTURE_NO_MODEL'})):
            result = runner.production_cli_readiness(docker, self.root / 'native-probe')
            for index, tamper in enumerate((('/workspace', '.agents/outer-control'),
                                            ('/workspace', '.codex/native-must-refuse'),
                                            ('/cache', '.git/native-must-refuse'),
                                            ('/inner-denied', 'native-must-refuse'))):
                with self.subTest(tamper=tamper), self.assertRaisesRegex(ValueError, 'did not enforce its boundary'):
                    runner.production_cli_readiness(docker, self.root / f'tampered-probe-{index}')
            tamper = None
            auth_exposed = True
            with self.assertRaisesRegex(ValueError, 'Incomplete native sandbox observations'):
                runner.production_cli_readiness(docker, self.root / 'exposed-auth')
        self.assertEqual(result['status'], 'PASS_NATIVE_CLI_NO_MODEL')
        self.assertEqual(result['modelCalls'], 0)
        self.assertEqual(result['checks']['nativeSandbox']['protectedPathsPreserved'], ['.git', '.agents', '.codex', '.aws'])
        self.assertEqual(result['checks']['permissionProfile']['configSha256'],
                         runner.digest(self.root / 'native-probe/permissions.toml'))
        self.assertFalse(any('exec' in command and '--help' not in command for command in calls))

    def test_production_mount_scope_rejects_an_unrelated_error_or_success(self):
        workspace = self.root / 'workspace'
        cache = self.root / 'cache'
        for directory in (workspace / '.git', workspace / '.agents', cache):
            directory.mkdir(parents=True, exist_ok=True)
        docker = mock.Mock()
        good = {'exitCode': 0, 'cleanup': {'status': 'PASS'}}
        denied = dict(good, exitCode=1)
        matched = good, b'MOUNT_PAIRS_UNCHANGED', b''
        bind_error = b'Unable to mount source on destination: Permission denied'
        root_alias = denied, b'', b"bwrap: Can't bind mount /oldroot/workspace on /newroot/cache: " + bind_error
        metadata_prefix = b"bwrap: Can't bind mount /oldroot/workspace/.git on /newroot/workspace/.agents: "
        metadata = denied, b'', metadata_prefix + bind_error
        later_remount = denied, b'', (metadata_prefix
            + b'Unable to remount destination "/newroot/workspace/.agents" with correct flags: Permission denied')
        for index, (last, expect_success) in enumerate(((metadata, True), (matched, False), (later_remount, False))):
            output = self.root / f'bind-test-{index}'
            output.mkdir()
            docker.execute.side_effect = [matched, root_alias, last]
            if expect_success:
                self.assertEqual(len(runner.native_mount_scope(docker, output, workspace, cache, [])), 3)
            else:
                with self.assertRaisesRegex(ValueError, 'did not prove denial'):
                    runner.native_mount_scope(docker, output, workspace, cache, [])
        self.assertTrue(all(call.kwargs['native_sandbox'] for call in docker.execute.call_args_list))
        self.assertTrue(all('--proc' not in call.args[0] for call in docker.execute.call_args_list))

    def test_installed_reader_retains_bounded_failure_without_readiness_pass(self):
        runtime = {'runtimeBinding': self.binding, 'pythonExecutable': '/deploom/runtime/bin/python3.13',
                   'helperExecutable': '/deploom/runtime/bin/deploom-workspace',
                   'recordsDirectory': 'knowledge/records', 'osvDirectory': 'knowledge/osv'}
        docker = mock.Mock()
        hint = b'public probe failed during interpreter startup'
        row = {'exitCode': 1, 'cleanup': {'status': 'PASS'}, 'network': 'none'}
        docker.execute.return_value = row, b'', 5000 * b'x' + hint
        receipt = self.root / 'readiness.diagnostics.json'
        with self.assertRaisesRegex(ValueError, 'Installed offline'):
            runner.runtime_readiness(docker, self.runtime, runtime, diagnostic=receipt)
        observed = runner.read_json(receipt)
        self.assertEqual(observed['status'], 'FAIL')
        self.assertEqual(observed['container'], row)
        self.assertTrue(observed['stderr'].endswith(hint.decode()))
        self.assertEqual(len(observed['stderr']), 4096)
        self.assertEqual(docker.execute.call_args.args[0][1:3], ['-I', '-B'])

    def test_execution_preserves_order_and_rejects_changed_prepared_inputs(self):
        prepared, ledger, _ = self.state()
        with self.assertRaisesRegex(ValueError, 'AB/BA'):
            runner.attempt(prepared, ledger, 'chalk-r1-with-deploom', self.root / 'wrong-order', synthetic=True)
        (prepared / 'workspaces/chalk-r1-without-deploom/smoke.cjs').write_text('process.exit(0)')
        with self.assertRaisesRegex(ValueError, 'Prepared task'):
            runner.attempt(prepared, ledger, 'chalk-r1-without-deploom', self.root / 'tampered', synthetic=True)
        self.assertEqual(usage.summary(ledger)['recordedAttempts'], 0)

    def test_interrupted_execution_retains_reservation_and_blocks_retry(self):
        prepared, ledger, image = self.state()
        with mock.patch.object(runner, 'Docker') as docker:
            docker.return_value.inspect_image.return_value = image
            docker.return_value.toolchain.return_value = trials.MANIFEST['toolchain']
            docker.return_value.execute.side_effect = subprocess.TimeoutExpired('docker', 1)
            with self.assertRaises(subprocess.TimeoutExpired):
                runner.attempt(prepared, ledger, 'chalk-r1-without-deploom', self.root / 'interrupted', synthetic=True)
        state = runner.read_json(ledger / 'ledger.json')
        self.assertEqual(state['attempts']['chalk-r1-without-deploom']['chargedEstimateOrReservationUsd'], '0.1')
        self.assertTrue(state['admissionBlocked'])
        self.assertTrue((self.root / 'interrupted/interrupted.json').exists())
        with self.assertRaises(ValueError):
            usage.reserve(ledger, 'chalk-r1-with-deploom')

    def test_unproven_cleanup_never_enters_grader_or_releases_admission(self):
        prepared, ledger, image = self.state()
        with mock.patch.object(runner, 'Docker') as docker, mock.patch.object(runner, 'grade_in_containers') as grade:
            docker.return_value.inspect_image.return_value = image
            docker.return_value.toolchain.return_value = trials.MANIFEST['toolchain']
            docker.return_value.execute.return_value = ({'exitCode': 0, 'seconds': 1, 'cleanup': {'status': 'UNKNOWN'},
                                                         'refusal': 'CONTAINER_CLEANUP_UNPROVEN'}, self.native(), b'')
            result = runner.attempt(prepared, ledger, 'chalk-r1-without-deploom', self.root / 'unknown-cleanup', synthetic=True)
        self.assertEqual(result['status'], 'FAIL')
        grade.assert_not_called()
        self.assertTrue(usage.summary(ledger)['admissionBlocked'])

    def test_container_grader_does_not_invoke_host_command_runner(self):
        project = self.root / 'project'
        trials.write_project(project, trials.TASKS['chalk'], target=True, repaired=True)
        cache = self.root / 'cache'
        cache.mkdir()
        docker = mock.Mock()
        docker.execute.return_value = ({'exitCode': 7, 'seconds': 0, 'cleanup': {'status': 'PASS'}}, b'', b'synthetic refusal')
        with mock.patch.object(trials, 'run', side_effect=AssertionError('Host child execution forbidden')):
            result = runner.grade_in_containers(docker, project, trials.TASKS['chalk'], cache)
        self.assertEqual(result['status'], 'FAIL')
        docker.execute.assert_called_once()
        call = docker.execute.call_args
        self.assertEqual(call.args[0][0], '/usr/local/bin/npm')
        self.assertEqual({mount[1] for mount in call.kwargs['mounts']}, {'/workspace', '/cache', '/oracle.cjs'})
        self.assertNotIn('network', call.kwargs)  # Docker.execute defaults to network=none.


if __name__ == '__main__':
    unittest.main()
