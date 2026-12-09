"""Negative identity controls for the separate installed knowledge data gate."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import installed_knowledge_candidate as guard
import knowledge_reader_inputs as pins
from installed_release_guard import validate_lock


class InstalledCandidateIdentityTests(unittest.TestCase):
    def test_origin_requires_exact_file_uri_and_archive_digest(self):
        wheel = Path("reader.whl").resolve()
        valid = {"url": wheel.as_uri(), "archive_info": {"hashes": {"sha256": pins.WHEEL_SHA}}}
        guard.verify_origin(valid, wheel, pins.WHEEL_SHA)
        for value in (
            {"url": "https://example.test/reader.whl", "archive_info": valid["archive_info"]},
            {**valid, "dir_info": {"editable": True}},
            {"url": wheel.as_uri()},
            {**valid, "archive_info": {"hashes": {"sha256": "0" * 64}}},
            {**valid, "archive_info": {"hashes": {"sha256": pins.WHEEL_SHA}, "hash": "sha256:" + "0" * 64}},
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                guard.verify_origin(value, wheel, pins.WHEEL_SHA)

    def test_installed_payload_is_bound_to_original_wheel_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            site = root / "site-packages"
            (site / "deploom_mcp").mkdir(parents=True)
            source = site / "deploom_mcp/reader.py"
            source.write_bytes(b"trusted = True\n")
            metadata = f"deploom_mcp-{pins.MCP_VERSION}.dist-info"
            (site / metadata).mkdir()
            (site / metadata / "RECORD").write_bytes(b"pip-rewritten-record")
            wheel = root / "test.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("deploom_mcp/reader.py", source.read_bytes())
                archive.writestr(metadata + "/RECORD", b"original-record")
            self.assertEqual(1, guard.verify_payload(wheel, site.resolve(), pins.MCP_VERSION))
            source.write_bytes(b"trusted = False\n")
            with self.assertRaisesRegex(ValueError, "PAYLOAD_CHANGED"):
                guard.verify_payload(wheel, site.resolve(), pins.MCP_VERSION)

    def test_traversal_cannot_become_an_installed_payload(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wheel = root / "test.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("deploom_mcp/../../outside", b"no")
            with self.assertRaisesRegex(ValueError, "MEMBER_INVALID"):
                guard.verify_payload(wheel, root, pins.MCP_VERSION)

    def test_candidate_cannot_enter_the_published_runtime_gate(self):
        with self.assertRaisesRegex(ValueError, "PUBLISHED_RELEASE_LOCK_NOT_READY"):
            validate_lock({"version": pins.MCP_VERSION, "commit": pins.MCP_HEAD,
                           "coreRevision": pins.CORE_HEAD, "sha256": pins.WHEEL_SHA})

    def test_missing_or_wrong_wheel_is_rejected_before_runtime_import(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / pins.WHEEL_NAME
            path.write_bytes(b"not the accepted wheel")
            with self.assertRaisesRegex(ValueError, "name or digest differs"):
                guard.check_installed_candidate(path)

    def test_source_pythonpath_is_refused(self):
        with patch.dict("os.environ", {"PYTHONPATH": "/source-checkout"}):
            with self.assertRaisesRegex(ValueError, "PYTHONPATH_FORBIDDEN"):
                guard.check_installed_candidate(Path("missing.whl"))


class AcceptedArtifactTests(unittest.TestCase):
    def documents(self):
        run = {"id": pins.MCP_RUN, "head_sha": pins.MCP_HEAD, "head_branch": "main",
               "status": "completed", "conclusion": "success", "event": "push",
               "path": ".github/workflows/ci.yml"}
        artifact = {"id": pins.MCP_ARTIFACT, "name": "installed-candidate-distributions",
                    "expired": False, "digest": "sha256:" + pins.ARCHIVE_SHA,
                    "workflow_run": {"id": pins.MCP_RUN, "head_sha": pins.MCP_HEAD}}
        return run, artifact

    def test_only_the_exact_completed_main_ci_artifact_is_admitted(self):
        with patch.object(pins, "public_document", side_effect=self.documents()):
            pins.verify_artifact_metadata()
        mutations = [
            (0, "head_sha", "0" * 40), (0, "status", "in_progress"),
            (0, "conclusion", "failure"), (0, "event", "pull_request"),
            (0, "path", ".github/workflows/other.yml"),
            (1, "id", pins.MCP_ARTIFACT + 1), (1, "expired", True),
            (1, "digest", "sha256:" + "0" * 64), (1, "name", "unreviewed-wheel"),
            (1, "workflow_run", {"id": pins.MCP_RUN + 1, "head_sha": pins.MCP_HEAD}),
        ]
        for document, key, value in mutations:
            values = copy.deepcopy(self.documents())
            values[document][key] = value
            with self.subTest(field=key), patch.object(pins, "public_document", side_effect=values):
                with self.assertRaisesRegex(ValueError, "accepted knowledge reader"):
                    pins.verify_artifact_metadata()


if __name__ == "__main__":
    unittest.main()
