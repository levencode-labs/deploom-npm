"""Synthetic controls only. No publication, live request or generated file survives these tests."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import prepare_wave2 as prep


class WaveTwoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / 'review'
        # Replay the two inputs replaced by the .33 release from NPM_COMMIT.
        # Only the tests use this checkout. The CLI must reject drift in all seven inputs.
        fixtures = Path(__file__).parent / 'fixtures' / 'npm-0.2.32'
        retained = {'ci/mcp-release.json': fixtures / 'mcp-release.json',
                    prep.WINDOWS: fixtures / 'windows-package.yml.txt'}
        checkout = self.root / 'checkout'
        for path in prep.TEMPLATES:
            target = checkout / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(retained.get(path, prep.ROOT / path).read_bytes())
        self.enterContext(patch.object(prep, 'ROOT', checkout))
        # Also exercise the generator when its test suite is checked out before the reader update.
        sources = dict(core=prep.public.TARGETS['wave1']['core'], mcp=('0.2.36', prep.MCP, prep.SOURCE))
        if 'wave2' not in prep.public.TARGETS:
            self.enterContext(patch.dict(prep.public.TARGETS, wave2=sources))
            self.enterContext(patch.dict(prep.public.MCP, wave2=(prep.CORE, prep.MANIFEST)))
        self.old = json.loads(prep.original('ci/mcp-release.json'))
        npm = 'https://github.com/' + prep.REPO
        mcp = 'https://github.com/' + prep.COMPONENT
        # Deliberately artificial test-only values cannot pass live verification.
        self.npm = dict(schema=1, scope='PUBLIC_NPM_READBACK_ONLY', status='PASS',
                        name='@levencode/deploom', version='0.2.32', tag='npm-v0.2.32', tagObject='a' * 40,
                        repository=prep.REPO, commit=prep.NPM_COMMIT, releaseOnMain=True, releaseId=1,
                        release=npm + '/releases/tag/npm-v0.2.32', run=npm + '/actions/runs/1',
                        distTags={'latest': '0.2.32'}, mcp=self.old, provenanceVerified=True, hostImmutable=True,
                        registryTarball='https://registry.npmjs.org/@levencode/deploom/-/deploom-0.2.32.tgz',
                        registrySha256='0' * 64, upstreamSha256='a' * 64, trustedRootSha256='b' * 64,
                        coreVersion='0.1.23', embeddedManifestSha256=prep.public.MCP['wave1'][1],
                        skillBundleSha256='b0b7736e705ce670728e7c1718f961d56f53b4750a420bc5132c4681df10b250',
                        integrity='sha512-' + 'A' * 86 + '==', archives={})
        for i, target in enumerate(prep.TARGETS):
            stem = 'levencode-deploom' if i == 0 else 'deploom-' + target
            self.npm['archives'][target] = dict(name=stem + '-0.2.32.tgz', files=310, bytes=10,
                                                 sha256=str(i) * 64, integrity=self.npm['integrity'])
        self.mcp = dict(status='PASS', repository=prep.COMPONENT, version='0.2.36',
                        tag='v0.2.36', package='deploom-mcp', commit=prep.MCP,
                        coreVersion='0.1.23', coreRevision=prep.CORE, coreFiles=164, coreSha256=prep.BUNDLE,
                        skillContract='2.0.34', skillBundleSha256=prep.SKILL, skillFiles=13,
                        manifestSha256=prep.MANIFEST, sourceInventorySha256=prep.SOURCE, sourceFiles=304,
                        release=mcp + '/releases/tag/v0.2.36', tagObject='c' * 40, releaseId=2,
                        run=mcp + '/actions/runs/2', mainCiRuns={'ci.yml': mcp + '/actions/runs/3',
                                                               'audit.yml': mcp + '/actions/runs/4'},
                        hostImmutable=True, assets={})
        for name in (prep.WHEEL, 'deploom_mcp-0.2.36.tar.gz', prep.public.SUMS, prep.public.EVIDENCE):
            self.mcp['assets'][name] = dict(url=mcp + '/releases/download/v0.2.36/' + name, size=10,
                                             digest='sha256:' + 'd' * 64)
        self.result = dict(schema=1, status='PASS', channel='wave2', scope='PUBLIC_COMPONENT_READBACK_ONLY',
                           components=[self.mcp])

    def generate(self):
        npm = self.root / 'npm.json'
        mcp = self.root / 'mcp.json'
        npm.write_text(json.dumps(self.npm))
        mcp.write_text(json.dumps(self.result))
        return prep.prepare(npm, mcp, prep.NPM_COMMIT, self.output)

    def test_missing_or_blocked_readback_stops_before_output(self):
        with self.assertRaises(prep.public.Blocked):
            prep.prepare(self.root / 'missing', self.root / 'missing', prep.NPM_COMMIT, self.output)
        self.result.update(status='BLOCKED')
        with self.assertRaises(prep.public.Blocked):
            self.generate()
        self.assertFalse(self.output.exists())

    def test_generator_rejects_each_changed_checkout_input(self):
        for path in prep.TEMPLATES:
            with self.subTest(path=path), patch.object(prep, 'live'):
                target = prep.ROOT / path
                original = target.read_bytes()
                target.write_bytes(original + b'\n')
                try:
                    with self.assertRaisesRegex(ValueError, 'Review changed qualification source') as error:
                        self.generate()
                    self.assertTrue(str(error.exception).endswith(path))
                    self.assertFalse(self.output.exists())
                finally:
                    target.write_bytes(original)

    def test_wrong_origin_old_component_wrong_core_or_missing_platform_cannot_qualify(self):
        for record, key, bad in (
            (self.npm, 'commit', '0' * 40), (self.npm, 'hostImmutable', False),
            (self.npm, 'provenanceVerified', 1), (self.npm, 'distTags', {'latest': '0.2.31'}),
            (self.npm, 'archives', {}), (self.npm, 'status', 'FAIL'),
            (self.npm, 'mcp', dict(self.old, sha256='f' * 64)),
            (self.result, 'channel', 'wave1'), (self.mcp, 'coreRevision', self.old['coreRevision']),
            (self.mcp, 'commit', self.old['commit']), (self.mcp, 'assets', {}),
            (self.mcp, 'skillBundleSha256', 'f' * 64),
        ):
            with self.subTest(key=key), patch.dict(record, {key: bad}), patch.object(prep, 'live') as live:
                with self.assertRaises(ValueError):
                    self.generate()
                live.assert_not_called()
                self.assertFalse(self.output.exists())

    def test_unverified_receipt_cannot_supply_its_own_release_hash(self):
        other = dict(self.mcp, assets={})
        with patch.object(prep.public, 'check', return_value=other):
            with self.assertRaisesRegex(ValueError, 'public verification'):
                self.generate()
        self.assertFalse(self.output.exists())

    def test_changed_release_source_stops_before_reading_the_archive_contract(self):
        altered = dict(sha=prep.NPM_COMMIT, tree=dict(sha='f' * 40))
        with patch.object(prep.public, 'check', return_value=self.mcp), patch.object(
                prep.public, 'api', return_value=altered) as api:
            with self.assertRaisesRegex(ValueError, 'Identity mismatch'):
                self.generate()
            api.assert_called_once_with(prep.REPO, 'git/commits/' + prep.NPM_COMMIT, 'NPM_SOURCE')
        self.assertFalse(self.output.exists())

    def test_live_inputs_bind_immutable_assets_and_registry_to_one_source(self):
        origin = self.npm
        archives = origin['archives']
        tag = origin['tag']
        entries = [dict(platform=target, tarball=row['name'], bytes=row['bytes'], integrity=row['integrity'])
                   for target, row in archives.items()]
        contract = dict(repository=prep.REPO, name=origin['name'], version='0.2.32', commit=prep.NPM_COMMIT,
                        mcp=self.old, platformArchives=entries[1:], **entries[0])
        raw = json.dumps(contract).encode()
        origin['upstreamSha256'] = prep.public.sha(raw)
        assets = [dict(name=row['name'], digest='sha256:' + row['sha256'], size=row['bytes'], state='uploaded')
                  for row in archives.values()]
        assets.append(dict(name='upstream.json', digest='sha256:' + origin['upstreamSha256'], state='uploaded'))
        results = {
            'NPM_SOURCE': dict(sha=prep.NPM_COMMIT, tree=dict(sha=prep.NPM_TREE)),
            'NPM_TAG': dict(ref='refs/tags/' + tag, object=dict(type='tag', sha=origin['tagObject'])),
            'NPM_ANNOTATION': dict(tag=tag, sha=origin['tagObject'], object=dict(type='commit', sha=prep.NPM_COMMIT)),
            'NPM_RELEASE': dict(id=1, tag_name=tag, immutable=True, draft=False, prerelease=False, assets=assets),
            'NPM_PUBLISH': dict(id=1, repository=dict(full_name=prep.REPO), head_sha=prep.NPM_COMMIT, event='push',
                                path='.github/workflows/publish-npm.yml', head_branch=tag, status='completed',
                                conclusion='success', html_url=origin['run']),
        }
        dist = dict(integrity=origin['integrity'], tarball=origin['registryTarball'])
        catalog = {'name': origin['name'], 'dist-tags': origin['distTags'], 'versions': {'0.2.32': {'dist': dist}}}
        with patch.object(prep.public, 'check', return_value=self.mcp), patch.object(
                prep.public, 'api', side_effect=lambda repo, path, key: results[key]), patch.object(
                prep.public, 'get', side_effect=lambda url, limit, key: raw if key == 'UPSTREAM' else json.dumps(catalog)):
            prep.live(origin, self.mcp)
            for row, change in [(assets[1], {'digest': 'sha256:' + 'a' * 64}),
                                (results['NPM_PUBLISH'], {'head_branch': 'main'}),
                                (results['NPM_RELEASE'], {'immutable': False}),
                                (dist, {'integrity': 'sha512-incorrect'}),
                                (catalog['versions'], {'0.2.33': {}})]:
                with self.subTest(change=change), patch.dict(row, change), self.assertRaises(ValueError):
                    prep.live(origin, self.mcp)

    def test_separate_overlay_qualifies_33_with_real_32_as_previous(self):
        with patch.object(prep, 'live') as live:
            report = self.generate()
            live.assert_called_once_with(self.npm, self.mcp)
        self.assertEqual(report['scope'], 'LOCAL_REVIEW_ONLY')
        self.assertFalse((self.output / prep.OLD).exists())
        self.assertFalse((self.output / prep.FLOW).exists())
        self.assertFalse((self.output / 'ci/mcp-release.json').exists())
        windows = (self.output / prep.WINDOWS).read_text()
        self.assertIn("$version -in @('0.2.32', '0.2.33')", windows)
        self.assertIn('ref: ' + prep.MCP, windows)
        workflow = (self.output / '.github/workflows/postmerge-cli-wave2.yml').read_text()
        for required in ('v0.2.36/', 'v0.2.33/', 'verify-published-release.py 0.2.32',
                         'deploom-$TARGET-0.2.33.tgz', 'levencode-deploom-0.2.33.tgz',
                         'macos-loopback-only', 'proxy-observed', 'linux-loopback-only',
                         'ubuntu-24.04-arm', 'ci/verify_archive_payloads.py', 'ci/prepare_security_scan.py'):
            self.assertIn(required, workflow)
        for stale in ('0.2.31', '0.2.35', 'v0.2.34/'):
            self.assertNotIn(stale, workflow)
        with self.assertRaisesRegex(ValueError, 'new review directory'):
            self.generate()


if __name__ == '__main__':
    unittest.main()
