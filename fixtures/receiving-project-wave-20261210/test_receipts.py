"""Mutation tests use real GitHub artifacts, never fabricated passing fixtures."""
import hashlib
import json
import pathlib
import tempfile
import unittest
import zipfile

import collect

HERE = pathlib.Path(__file__).resolve().parent
COHORT = json.loads((HERE / 'cohort-v1.json').read_text())
MATRIX = json.loads((HERE / 'matrix-v1.json').read_text())
HISTORY = HERE / 'history/48507410752'


class Receipts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.use('E01-darwin')

    def use(self, identity):
        self.cell = next(x for x in MATRIX['rows'] if x['id'] == identity)
        self.case = next(x for x in COHORT['cases'] if x['id'] == self.cell['case'])
        self.project = COHORT['projects'][self.case['project']]
        self.folder = self.root / identity
        artifact = next(x for x in json.loads((HISTORY / 'artifact-identity.json').read_text())
                        if x['name'] == 'receiving-' + identity + '-attempt-1')
        file = HISTORY / artifact['archive']
        self.assertEqual(collect.sha(file), artifact['sha256'])
        with zipfile.ZipFile(file) as archive:
            self.assertTrue(all((self.folder / member.filename).resolve().is_relative_to(self.folder)
                                and member.file_size <= 2_000_000 for member in archive.infolist()))
            archive.extractall(self.folder)
        self.report = json.loads((self.folder / 'receipt.json').read_text())

    def check(self):
        return collect.validate(self.report, self.folder, self.case, self.project, self.cell)

    def test_real_native_receipt(self):
        self.assertEqual(self.check(), 'NO_CHANGE')

    def test_tamper(self):
        (self.folder / 'baseline/install.log').write_text('altered')
        self.assertRaisesRegex(ValueError, 'CONTENT_MISMATCH', self.check)

    def test_changed_source(self):
        self.report['sourceCommit'] = '0' * 40
        self.assertRaisesRegex(ValueError, 'SOURCE_IDENTITY', self.check)

    def test_faked_platform(self):
        self.report['platform'] = 'Linux'
        self.assertRaisesRegex(ValueError, 'NATIVE_PLATFORM', self.check)

    def test_forged_pass_from_failure(self):
        self.report['phases'][1]['commands'][1]['exitCode'] = 2
        self.assertRaisesRegex(ValueError, 'PROMOTED_FAILED', self.check)

    def test_missing_original_check(self):
        self.report['phases'][1]['commands'].pop()
        self.assertRaisesRegex(ValueError, 'MISSING_DECLARED_CHECK', self.check)

    def test_duplicate_baseline(self):
        self.report['phases'][1] = self.report['phases'][0]
        self.assertRaisesRegex(ValueError, 'MISSING_BASELINE_OR_FINAL_PASS', self.check)

    def test_reused_command_log(self):
        cmds = self.report['phases'][0]['commands']
        cmds[1]['log'] = cmds[0]['log']
        self.assertRaisesRegex(ValueError, 'UNBOUND_COMMAND_LOG', self.check)

    def test_replaced_check(self):
        self.report['phases'][1]['commands'][-1]['command'] = ['node', '-e', 'process.exit(0)']
        self.assertRaisesRegex(ValueError, 'COMMAND_IDENTITY', self.check)

    def test_wrong_lock_even_if_unchanged(self):
        phase = self.report['phases'][0]
        phase['lockSha256'] = phase['lockAfterChecksSha256'] = 'a' * 64
        self.assertRaisesRegex(ValueError, 'LOCK_CHANGED', self.check)

    def test_wrong_installed_identity(self):
        self.report['phases'][1]['installedDependencies']['eslint']['version'] = '9.15.0'
        self.assertRaisesRegex(ValueError, 'INSTALLED_IDENTITY', self.check)

    def test_wrong_manager(self):
        self.report['manager'] = 'npm'
        self.assertRaisesRegex(ValueError, 'TOOLCHAIN', self.check)

    def test_missing_negative(self):
        self.report['negativeControls'] = []
        self.assertRaisesRegex(ValueError, 'NEGATIVE_CONTROL', self.check)

    def test_unrelated_negative(self):
        self.report['negativeControls'][0]['artifactSha256'] = 'a' * 64
        self.assertRaisesRegex(ValueError, 'NEGATIVE_CONTROL', self.check)

    def test_missing_prerequisite(self):
        self.use('R01-win32')
        del self.report['phases'][1]['baselinePrerequisitePatch']
        self.assertRaisesRegex(ValueError, 'PATCH_IDENTITY', self.check)

    def test_unreported_failed_resolution(self):
        self.use('T02-linux')
        self.report['phases'][1]['commands'][0]['exitCode'] = 0
        self.assertRaisesRegex(ValueError, 'RESOLUTION_REPAIR', self.check)

    def test_browser_identity_even_when_rehashed(self):
        self.use('V01-linux')
        file = self.folder / 'baseline/firefox.json'
        value = json.loads(file.read_text())
        value['engine'] = 'chromium'
        file.write_text(json.dumps(value))
        item = next(x for x in self.report['files'] if x['path'] == 'baseline/firefox.json')
        item.update(sha256=collect.sha(file), bytes=file.stat().st_size)
        self.assertRaisesRegex(ValueError, 'BROWSER_IDENTITY', self.check)

    def test_vite_browser_was_observed(self):
        self.use('V02-linux')
        self.report['requestedBrowsers'] = []
        self.assertRaisesRegex(ValueError, 'TOOLCHAIN', self.check)

    def test_vite_asset_hash_mismatch(self):
        self.use('V01-linux')
        asset = next(x for x in self.report['phases'][-1]['outputs'] if x['path'].endswith('.css'))
        asset['sha256'] = 'f' * 64
        self.assertRaisesRegex(ValueError, 'BROWSER_ASSET', self.check)

    def test_missing_manager_rows_never_make_a_complete_wave(self):
        summary = collect.collect(self.root, self.root / 'summary')
        self.assertEqual(summary['status'], 'INCOMPLETE')
        self.assertEqual(len(summary['managerRows']), 10)
        self.assertTrue(all(row['status'] == 'MISSING' for row in summary['managerRows']))

    def test_plan_retains_all_five_directions(self):
        self.assertEqual(hashlib.sha256((HERE / 'cohort-v1.json').read_bytes()).hexdigest(),
                         '2034a80dc6645c0e87b6009de912229c0398c62b19bcbd15effdb13b4ce06801')
        self.assertEqual(collect.sha(HERE / 'matrix-v1.json'), '204cdd196a566ec9a03839324ad8cf5fbe7165638936bef0ff90bf6a67d06de8')
        self.assertEqual(len(COHORT['cases']), 10)
        directions = {x['direction'] for x in COHORT['cases']}
        self.assertEqual(len(directions), 5)
        for direction in directions:
            self.assertEqual(sum(x['direction'] == direction for x in COHORT['cases']), 2)
        self.assertGreaterEqual(len({x['project'] for x in COHORT['cases']}), 5)


if __name__ == '__main__':
    unittest.main()
