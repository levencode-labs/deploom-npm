"""The release proof must reject an old wheel, editable install and wrong hash."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from installed_release_guard import STAGE_A, check_installed, validate_lock, verify_direct_url
from retained_mcp_tests import _fixture_for, verified_inputs


def lock():
    return dict(STAGE_A, repository="levencode-labs/deploom-mcp", tag="v0.2.34",
                sha256="38bf385854cedb97734d5f86d38803d2bba49ce106a1e36d3bded2b89cabc5ad",
                url="https://github.com/levencode-labs/deploom-mcp/releases/download/v0.2.34/deploom_mcp-0.2.34-py3-none-any.whl")


class InstalledReleaseGuardTests(unittest.TestCase):
    def test_retained_fixture_uses_distinct_pins_for_signed_lifetime_readers(self):
        self.assertEqual(_fixture_for("0.2.34"), (
            STAGE_A["commit"], "f40f4654cc93956b4c991ddf3d580e195103f725ed7bf363f250a994738732a5"))
        for version in ("0.2.35", "0.2.36", "0.2.37", "0.2.38", "0.2.39", "0.2.40", "0.2.41", "0.2.42", "0.2.43", "0.2.44", "0.2.45", "0.2.46", "0.2.47", "0.2.48", "0.2.49", "0.2.50", "0.2.51", "0.2.52", "0.2.53", "0.2.54"):
            self.assertEqual(_fixture_for(version), (
                "2baea63d9a2440067b5462660d9b5f6cda0d5456",
                "6a301daf8cac8f36754e9676427a02c732c506fd74bb1841cc11c3eaf3e47f09"))
        with self.assertRaisesRegex(ValueError, "UNSUPPORTED_RETAINED_TEST_RUNTIME"):
            _fixture_for("0.2.33")

    def test_declared_version_cannot_select_tests_before_published_installation_check(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "release.json"
            for version in ("0.2.34", "0.2.35", "0.2.36", "0.2.37", "0.2.38", "0.2.39", "0.2.40", "0.2.41", "0.2.42", "0.2.43", "0.2.44", "0.2.45", "0.2.46", "0.2.47", "0.2.48", "0.2.49", "0.2.50", "0.2.51", "0.2.52", "0.2.53", "0.2.54"):
                source.write_text(json.dumps(dict(lock(), version=version, sha256="0" * 64)))
                with self.assertRaisesRegex(ValueError, "PUBLISHED_RELEASE_LOCK_NOT_READY"):
                    verified_inputs(source)
            source.write_text(json.dumps(lock()))
            with patch.dict(os.environ, {"PYTHONPATH": "/source/checkout"}):
                with self.assertRaisesRegex(ValueError, "PYTHONPATH_FORBIDDEN"):
                    verified_inputs(source)

    def test_another_well_formed_wheel_digest_is_rejected(self):
        candidate = lock()
        candidate["sha256"] = "a" * 64
        with self.assertRaises(ValueError):
            validate_lock(candidate)

    def test_previous_runtime_and_wrong_source_cannot_satisfy_stage_a(self):
        for key, value in (("version", "0.2.33"), ("commit", "b" * 40),
                           ("coreRevision", "c" * 40), ("tag", "v0.2.33"),
                           ("url", "file:///tmp/deploom.whl"), ("sha256", "unknown")):
            candidate = lock()
            candidate[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_lock(candidate)

    def test_published_stage_a_stays_accepted_with_its_actual_wheel_digest(self):
        expected = lock()
        self.assertEqual(validate_lock(expected), expected)
        self.assertEqual(STAGE_A, {
            "version": "0.2.34",
            "commit": "0c990137e3b713f944cd7a053f04d0e8470af337",
            "coreRevision": "8c65fc7311062169d1b1e058c5463a39efaed3d9",
        })

    def test_published_wave_one_rejects_ci_and_knowledge_wheels_and_unbundled_core(self):
        published = {
            "repository": "levencode-labs/deploom-mcp",
            "version": "0.2.35", "tag": "v0.2.35",
            "commit": "3cca15d1aa968464182fdd6efa172796eb92e873",
            "coreRevision": "c82cc9ff459960f8e814516ef90a262243df32d6",
            "sha256": "b5f0d55a716e61e16b9a765f28ee52f32c54cf882abb4cc97e1a42e50c947269",
            "url": "https://github.com/levencode-labs/deploom-mcp/releases/download/v0.2.35/deploom_mcp-0.2.35-py3-none-any.whl",
        }
        self.assertEqual(validate_lock(published), published)
        for key, value in (
            ("sha256", "43790abdb6787555f28727f184eee7485030974215038441b8bdb96c30b6d124"),
            ("sha256", "275cabb262e9192043f517f5c45cb2f66a0b168d400583d0a2a887a7e3c1810f"),
            ("coreRevision", "d9f6e149994c9587fe4c375d9e801008bf93e69d"),
            ("commit", STAGE_A["commit"]), ("url", lock()["url"]), ("tag", lock()["tag"]),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_lock({**published, key: value})

    def test_wave_two_requires_the_published_wheel_and_its_exact_sources(self):
        published = {
            "repository": "levencode-labs/deploom-mcp",
            "version": "0.2.36", "tag": "v0.2.36",
            "commit": "435cd5be866336cc832aaa37163ba20cf8e58fff",
            "coreRevision": "d9f6e149994c9587fe4c375d9e801008bf93e69d",
            "sha256": "762b090387d148fe5b3f547eeb940a642ed6a6a2a90348f727bab62695d31934",
            "url": "https://github.com/levencode-labs/deploom-mcp/releases/download/v0.2.36/deploom_mcp-0.2.36-py3-none-any.whl",
        }
        self.assertEqual(validate_lock(published), published)
        for key, value in (
            ("sha256", "e900817062d512d181696428af18dc7ef59b133d7d69ecc6f67cf7cca786e32e"),
            ("sha256", "28f1459869a32c5d44c9683fda61db8bc66d9112b2f0bd75340f7f522a69be47"),
            ("coreRevision", "c82cc9ff459960f8e814516ef90a262243df32d6"),
            ("commit", "4369b4b09c4bf62b356168846695654cfa73d0a5"),
            ("url", lock()["url"]), ("tag", "v0.2.35"), ("repository", "other/deploom-mcp"),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_lock({**published, key: value})

    def test_published_054_matches_the_installed_and_typed_reader_pins(self):
        root = Path(__file__).parent
        release = json.loads((root / "mcp-release.json").read_bytes())
        self.assertEqual(release, json.loads((root / "typed-reader-release.json").read_bytes()))
        self.assertEqual(release["version"], "0.2.54")
        requirements = (root.parent / "bin" / "posix-requirements.txt").read_text().splitlines()
        self.assertEqual([row for row in requirements if row.startswith("deploom-mcp @ ")],
                         [f"deploom-mcp @ {release['url']} --hash=sha256:{release['sha256']}"])
        self.assertEqual(validate_lock(release), release)
        for key, wrong in (("commit", "435cd5be866336cc832aaa37163ba20cf8e58fff"), ("sha256", "762b090387d148fe5b3f547eeb940a642ed6a6a2a90348f727bab62695d31934"),
                           ("tag", "v0.2.36"), ("coreRevision", "0" * 40),
                           ("commit", "964053a80cb96a47b34cf64ec2ba745ac005dbf2"),
                           ("sha256", "139577318ac07050be3d9ce4b64caf222ba52bb966f3224f9aea373e092fc590"),
                           ("tag", "v0.2.37"), ("url", release["url"].replace("0.2.54", "0.2.37")),
                           ("commit", "c25cb23d8a8fa105f9a6c6be68c31b7788e013fe"),
                           ("sha256", "6b573b1d67560ed47f593acd5d17b0f382058f64302c427ec06a5469571d0383"),
                           ("coreRevision", "d9f6e149994c9587fe4c375d9e801008bf93e69d"),
                           ("tag", "v0.2.38"), ("url", release["url"].replace("0.2.54", "0.2.38")),
                           ("commit", "ebe81631b3f077786aabcd976e970bbe36b423a9"),
                           ("sha256", "d09e05533e73e84d0c10214c4aebba536c4b5b1e2df06ec0f096a8da085355fa"),
                           ("coreRevision", "48161ef87d02e06020d89595ec38397b4335a3a0"),
                           ("tag", "v0.2.39"), ("url", release["url"].replace("0.2.54", "0.2.39")),
                           ("commit", "f6fc64afb8caf31f6dd45de27cf5658234ffda7b"),
                           ("sha256", "b8f8633e2660b7648ed021a740d349f9cc86f6d5e155e17b280740d65550d7db"),
                           ("tag", "v0.2.40"), ("url", release["url"].replace("0.2.54", "0.2.40")),
                           ("commit", "f84f01c4442570c4cab802280f1ac2899d813357"),
                           ("sha256", "075be99115949b906b0850152cd5c30dd511c5faae502d8406c6b476019b7cb9"),
                           ("tag", "v0.2.41"), ("url", release["url"].replace("0.2.54", "0.2.41")),
                           ("commit", "8f60c7bc2588b70dd5841ecfdf6c3a0a2e9fbf3d"), ("sha256", "fbf93b05008b858fe59da0f4d6ecd483449fe2da60dc3cbba3098c2ba67735a9"),
                           ("coreRevision", "06b2dfa2662ddf1f2846adebfb7313c59623abdf"), ("tag", "v0.2.42"),
                           ("url", release["url"].replace("0.2.54", "0.2.42")),
                           ("commit", "d10d5c008c337b9d3fedfa752612cb8084a57532"), ("sha256", "60b3eb3c68b8072fa8feaf29e8e5f857f6382bf52e34c4f39bda8441ab6a5b7b"),
                           ("coreRevision", "0a276fa5453b5fc760e2cae8a0678c8ac7f6eb24"), ("tag", "v0.2.43"),
                           ("url", release["url"].replace("0.2.54", "0.2.43")),
                           ("commit", "8cbf2b54b9fce4bc9a5b0edc0c6c443783410d35"), ("sha256", "4d6746ec9c731510ca7ae2d1f430f7887e2a80bad42264834b8283f428e19e4c"),
                           ("tag", "v0.2.44"),
                           ("url", release["url"].replace("0.2.54", "0.2.44")),
                           ("commit", "18e08936cf2865e85140ea51a7a3b69bd8183a27"), ("sha256", "a940df8f06b454ea59e2898f0afb79c7921e0d08ddc0deab959ea3917651806c"),
                           ("tag", "v0.2.45"),
                           ("url", release["url"].replace("0.2.54", "0.2.45")),
                           ("commit", "cf8e57f3fab3f5136c69303fae7c2c4b61996016"), ("sha256", "4d6504eb331e6b9fa7ecd64dd22c41ec0c6f8461918c4ca50f70cbd360e248e3"),
                           ("tag", "v0.2.46"),
                           ("url", release["url"].replace("0.2.54", "0.2.46")),
                           ("commit", "70f63dbc3170c22ef5137815fcc7c0d762efb6cd"), ("sha256", "7dd3ba81db1a22145622b114a011aff499be171b739b9a027971cff892fb842f"),
                           ("tag", "v0.2.47"),
                           ("url", release["url"].replace("0.2.54", "0.2.47")),
                           ("commit", "e750eb2c9d3104acdb0c4b5640f77a7036ec6aec"), ("sha256", "7f0a16c6a8385caf230e65bf5b037c3ca353f327510831cb7fdc51dd65602bbc"),
                           ("tag", "v0.2.48"),
                           ("url", release["url"].replace("0.2.54", "0.2.48")),
                           ("commit", "75abb8527e1de41410767909af4e3153693d287c"), ("sha256", "bb6990c2f58684016018e8e93165bf7c156a3d61e4861879fff04ea7c767177d"),
                           ("tag", "v0.2.49"),
                           ("url", release["url"].replace("0.2.54", "0.2.49")),
                           ("commit", "b3812f1c16e5d58e307db2cd9cb3ac6c4c762826"), ("sha256", "76efbcfa2186c7c2393dfdc154a3e71de8791d949bba9e8725d24037bb8ec90b"),
                           ("tag", "v0.2.50"),
                           ("url", release["url"].replace("0.2.54", "0.2.50")),
                           ("commit", "61ca0eb3b7f2902845456ddacf2523ed9d13987d"), ("sha256", "2ea2ee73f445a4dea0be3687cc8fc0bbeacc133e1f06bb588b501c868c199c14"),
                           ("tag", "v0.2.51"),
                           ("url", release["url"].replace("0.2.54", "0.2.51")),
                           ("commit", "a0df5dd0d6447283fc31199f3b6cb631988b4494"), ("sha256", "1a281e5bbec5b1f599c9618d1a302e046ee7e7480171f05821f69e236199b4c9"),
                           ("tag", "v0.2.52"),
                           ("url", release["url"].replace("0.2.54", "0.2.52")),
                           ("commit", "299f9b15a938f0c921234ddda370056362677d6b"), ("sha256", "cc03a9894a8d9c333880c1347840a47477aabcc466d00b1abec98a0515f6d735"),
                           ("tag", "v0.2.53"),
                           ("url", release["url"].replace("0.2.54", "0.2.53"))):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_lock({**release, key: wrong})

    def test_candidate_cannot_self_declare_publication_authority(self):
        candidate = lock()
        candidate.update(version="0.2.35", tag="v0.2.35",
                         url="https://github.com/levencode-labs/deploom-mcp/releases/download/v0.2.35/deploom_mcp-0.2.35-py3-none-any.whl")
        with self.assertRaisesRegex(ValueError, "PUBLISHED_RELEASE_LOCK_NOT_READY"):
            validate_lock(candidate)

    def test_exact_origin_is_required_without_an_editable_escape(self):
        expected = lock()
        origin = {"url": expected["url"], "archive_info": {"hashes": {"sha256": expected["sha256"]}}}
        verify_direct_url(origin, expected)
        for candidate in (
            dict(origin, url="file:///tmp/local.whl"), dict(origin, dir_info={"editable": True}),
            dict(origin, dir_info={"editable": False}), dict(origin, archive_info={}),
            dict(origin, archive_info={"hashes": {"sha256": "f" * 64}}),
            dict(origin, archive_info={"hashes": {"sha256": expected["sha256"]}, "hash": "sha256=" + "f" * 64}),
            dict(origin, archive_info={"hashes": {"sha256": "f" * 64}, "hash": "sha256=" + expected["sha256"]}),
            dict(origin, archive_info=[]),
        ):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                verify_direct_url(candidate, expected)

    def test_pythonpath_rejects_before_importing_a_runtime(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "release.json"
            source.write_text(json.dumps(lock()))
            with patch.dict(os.environ, {"PYTHONPATH": "/source/checkout"}):
                with self.assertRaisesRegex(ValueError, "PYTHONPATH_FORBIDDEN"):
                    check_installed(source)


if __name__ == "__main__":
    unittest.main()
