"""Controls for retaining the complete native candidate matrix."""
import json
from pathlib import Path
import tempfile
import unittest

import aggregate
import stage


class AggregateTests(unittest.TestCase):
    def fixture(self, root, *, published=False):
        identity = {"mcpVersion": stage.MCP_VERSION, "mcpHead": stage.MCP_HEAD, "coreVersion": "0.1.23",
                    "coreHead": stage.CORE_HEAD, "wheelSha256": stage.WHEEL_SHA,
                    "coreContentSha256": stage.CORE_CONTENT_SHA, "skillBundleSha256": stage.SKILL_SHA,
                    "artifactId": stage.MCP_ARTIFACT, "mcpRunId": stage.MCP_RUN, "artifactSha256": stage.ARCHIVE_SHA}
        status = "EXACT_CANDIDATE_WHEEL_INSTALLED"
        staged = {"npmVersion": stage.NPM_VERSION}
        if published:
            del identity["artifactId"], identity["artifactSha256"]
            identity.update(wheelSha256=stage.RELEASE_WHEEL_SHA, releaseUrl=stage.RELEASE_URL,
                            mcpRunId=stage.RELEASE_RUN)
            status = "EXACT_RELEASE_WHEEL_INSTALLED"
            staged["npmCommit"] = "a" * 40
        for target in aggregate.TARGETS:
            folder = root / ("cli-postmerge-" + target)
            folder.mkdir()
            name = f"levencode-deploom-{stage.NPM_VERSION}.tgz" if target == "win32-x64" else f"deploom-{target}-{stage.NPM_VERSION}.tgz"
            archive = folder / name
            archive.write_bytes(b"retained fixture bytes")
            (folder / "archive.sha256").write_text(stage.charge(archive))
            (folder / "stage-identity.json").write_text(json.dumps({**identity, **staged}))
            receipt = {"status": "PASS", "scope": "NONPUBLISHING_QUALIFICATION", "candidateRuntime": {
                **identity, "status": status, "runtimeReleaseAccepted": False,
                "sourceImportsAllowed": False, "installedArchiveFilesVerified": 123}}
            (folder / "receipt.json").write_text(json.dumps(receipt))

    def test_complete_matrix_retains_four_archives_without_release_authority(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.fixture(root)
            result = aggregate.aggregate(root, "a" * 40)
            self.assertEqual(len(result["archives"]), 4)
            self.assertFalse(result["runtimeReleaseAccepted"])
            self.assertEqual(result["modelRuns"], 0)

    def test_release_matrix_requires_its_own_source_and_wheel_on_every_host(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.fixture(root, published=True)
            result = aggregate.aggregate(root, "a" * 40, published=True)
            self.assertEqual(result["runtime"]["wheelSha256"], stage.RELEASE_WHEEL_SHA)
            self.assertNotIn("artifactId", result["runtime"])
            self.assertFalse(result["runtimeReleaseAccepted"])
            with self.assertRaisesRegex(ValueError, "exact installed"):
                aggregate.aggregate(root, "b" * 40, published=True)
            with self.assertRaisesRegex(ValueError, "exact installed"):
                aggregate.aggregate(root, "a" * 40)
            path = root / "cli-postmerge-linux-arm64/receipt.json"
            receipt = json.loads(path.read_bytes())
            receipt["candidateRuntime"]["wheelSha256"] = stage.WHEEL_SHA
            path.write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError, "exact installed"):
                aggregate.aggregate(root, "a" * 40, published=True)

    def test_missing_platform_cannot_be_renamed_as_a_smaller_success(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.fixture(root)
            (root / "cli-postmerge-linux-arm64").rename(root / "unrelated")
            with self.assertRaisesRegex(ValueError, "complete four-platform"):
                aggregate.aggregate(root, "a" * 40)

    def test_previous_runtime_or_unrun_receipt_cannot_qualify_candidate(self):
        for field, value in (("status", "NOT_RUN"), ("mcpHead", "0" * 40), ("sourceImportsAllowed", True)):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                self.fixture(root)
                path = root / "cli-postmerge-win32-x64/receipt.json"
                data = json.loads(path.read_bytes())
                data["candidateRuntime"][field] = value
                path.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, "exact installed"):
                    aggregate.aggregate(root, "a" * 40)

    def test_changed_archive_is_not_accepted_under_original_digest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.fixture(root)
            next((root / "cli-postmerge-linux-x64").glob("*.tgz")).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "archive digest"):
                aggregate.aggregate(root, "a" * 40)


if __name__ == "__main__":
    unittest.main()
