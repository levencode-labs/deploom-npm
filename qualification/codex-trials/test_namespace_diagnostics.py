"""Classification controls; no real namespace or Docker operation is invoked."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import namespace_diagnostics as diag


def sample(**changes):
    result = {'facts': {'kernelRelease': 'fixed-kernel', 'NoNewPrivs': '1'},
              'probes': {name: 0 for name in diag.PROBES}}
    result['probes'].update(changes)
    return result


def encoded(value):
    return '\n'.join(json.dumps({'type': 'fact', 'key': k, 'value': v}) for k, v in value['facts'].items()).encode() + b'\n' + \
        '\n'.join(json.dumps({'type': 'probe', 'name': k, 'errno': v}) for k, v in value['probes'].items()).encode()


class NamespaceDiagnosticsTests(unittest.TestCase):
    def test_denial_added_in_container_is_not_falsely_attributed_to_seccomp(self):
        self.assertEqual(diag.classify(sample(), sample(clone_user=1)),
                         'CONTAINER_BOUNDARY_ADDS_DENIAL_MECHANISM_UNATTRIBUTED')

    def test_host_denial_does_not_exonerate_container_policy(self):
        self.assertEqual(diag.classify(sample(clone_user=1), sample(clone_user=1)),
                         'HOST_NAMESPACE_PRIMITIVE_ALREADY_DENIED_CONTAINER_CAUSE_NOT_EXCLUDED')

    def test_different_docker_desktop_kernel_cannot_be_compared_as_same_host(self):
        container = sample(); container['facts']['kernelRelease'] = 'another-kernel'
        self.assertEqual(diag.classify(sample(), container), 'HOST_KERNEL_DIFFERS_NO_DIRECT_COMPARISON')

    def test_primitive_success_never_means_complete_native_sandbox_acceptance(self):
        self.assertEqual(diag.classify(sample(), sample()),
                         'NO_ADDITIONAL_DENIAL_OBSERVED_FULL_NATIVE_SANDBOX_STILL_UNPROVEN')

    def test_truncated_or_duplicate_receipts_are_rejected(self):
        raw = encoded(sample())
        self.assertEqual(diag.parse(raw), sample())
        for invalid in (raw + b'\n' + raw, raw.split(b'\n', 1)[0], raw.replace(b'"NoNewPrivs", "value": "1"', b'"NoNewPrivs", "value": "0"')):
            with self.subTest(invalid=invalid[:60]), self.assertRaises(ValueError):
                diag.parse(invalid)

    def test_missing_compiler_is_retained_and_never_weakens_docker(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / 'diagnostic'
            image_file = Path(temporary) / 'image-id'
            with mock.patch.object(diag.os, 'getuid', return_value=1001, create=True), \
                 mock.patch.object(diag.os, 'geteuid', return_value=1001, create=True), \
                 mock.patch.object(diag.os, 'name', 'posix'), mock.patch.object(diag.platform, 'machine', return_value='x86_64'), \
                 mock.patch.object(diag.shutil, 'which', return_value=None), mock.patch.object(diag.runner, 'Docker') as docker:
                with self.assertRaisesRegex(ValueError, 'compiler'):
                    diag.run(image_file, output)
                docker.assert_not_called()
            receipt = json.loads((output / 'namespace-diagnostics.json').read_text())
            self.assertEqual(receipt['status'], 'DIAGNOSTIC_INCOMPLETE')
            self.assertFalse(receipt['productionAcceptance'])
            self.assertFalse(receipt['policyChanged'])
            self.assertEqual(receipt['modelCalls'], 0)

    def test_collection_adds_only_readonly_probe_and_never_relaxes_execution_flags(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); output = root / 'diagnostic'
            image_file = root / 'image-id'; image_file.write_text('sha256:' + '1' * 64)
            def host(argv, directory, label, timeout=30):
                if label == 'compile':
                    (directory / 'namespace-probe').write_bytes(b'synthetic binary')
                    return b''
                return encoded(sample())
            with mock.patch.object(diag.os, 'getuid', return_value=1001, create=True), \
                 mock.patch.object(diag.os, 'geteuid', return_value=1001, create=True), \
                 mock.patch.object(diag.platform, 'machine', return_value='x86_64'), \
                 mock.patch.object(diag, 'host_command', side_effect=host), \
                 mock.patch.object(diag.shutil, 'which', return_value=str(Path(__file__))), \
                 mock.patch.object(diag.runner, 'Docker') as docker:
                # Exercise host-specific collection on Linux; the parsing and
                # classification controls above remain platform independent.
                if diag.os.name == 'nt':
                    with self.assertRaisesRegex(ValueError, 'Linux x64'):
                        diag.run(image_file, output)
                    docker.assert_not_called()
                    return
                docker.return_value.inspect_image.return_value = {'role': 'production'}
                docker.return_value.control.return_value.stdout = b'{}'
                docker.return_value.execute.return_value = ({'exitCode': 0, 'cleanup': {'status': 'PASS'}}, encoded(sample(clone_user=1)), b'')
                receipt = diag.run(image_file, output)
                call = docker.return_value.execute.call_args
                self.assertEqual(call.args[0], ['/namespace-probe'])
                self.assertEqual(call.kwargs, {'mounts': [(output / 'namespace-probe', '/namespace-probe', True)],
                                                'timeout': 15, 'output_limit': 65536})
                self.assertFalse(receipt['productionAcceptance'])
                self.assertFalse(receipt['policyChanged'])
                self.assertEqual(receipt['classification'], 'CONTAINER_BOUNDARY_ADDS_DENIAL_MECHANISM_UNATTRIBUTED')


if __name__ == '__main__':
    unittest.main()
