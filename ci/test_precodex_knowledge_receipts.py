"""Synthetic receipt transport tests. These are never migration execution evidence."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import precodex_knowledge_receipts as receipts


class PreCodexKnowledgeReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.commit = receipts.git(receipts.ROOT, "rev-parse", "HEAD").decode().strip()
        cls.inputs, cls.payloads = receipts.source_inputs(receipts.ROOT, cls.commit)
        cls.manifest = receipts.read_json(cls.payloads["cases.json"])

    def synthetic_report(self, identity="babel"):
        expected = self.manifest["cases"][identity]
        profiles = [{"dependencies": receipts.read_json(self.payloads[arm + "/package.json"])["dependencies"],
                     "lockSha256": receipts.sha256(self.payloads[arm + "/package-lock.json"])} for arm in expected["arms"]]
        case = {"id": identity, "status": "passed", **{key: expected[key] for key in ("package", "from", "to")},
                "profiles": profiles, "negatives": receipts.CONTROL_SETS[identity]}
        if identity in receipts.BROWSER_CASES:
            case["browser"] = {"name": "Chromium", "distribution": "chromium-headless-shell", "version": "141.0.7390.37",
                               "playwright": "1.56.1", "binarySha256": "a" * 64}
        return {"schema": 1, "sourceCommit": self.commit, "sourceClean": True,
                "inputs": self.inputs, "inputSha256": receipts.sha256(json.dumps(self.inputs, separators=(",", ":")).encode()),
                "platform": "linux", "arch": "x64", "node": "v24.18.0", "workflow": {"runId": "123456", "attempt": "1"},
                "tools": {"dependencies": receipts.read_json(self.payloads["tools/package.json"])["dependencies"],
                          "lockSha256": receipts.sha256(self.payloads["tools/package-lock.json"])}, "cases": [case]}

    def validate(self, report):
        return receipts.validate_report(report, self.inputs, self.payloads, self.commit, 123456)

    def test_synthetic_source_bound_report_passes_transport_validation(self):
        self.assertEqual(self.validate(self.synthetic_report())["id"], "babel")

    def test_source_runtime_run_and_tool_mutations_are_rejected(self):
        for field, value in (("sourceCommit", "a" * 40), ("sourceClean", False), ("inputs", []),
                             ("inputSha256", "0" * 64), ("platform", "darwin"), ("arch", "arm64"),
                             ("node", "v24.22.3"), ("workflow", {"runId": "999", "attempt": "1"}),
                             ("workflow", {"runId": "123456", "attempt": "0"}), ("tools", {})):
            with self.subTest(field=field, value=value):
                report = self.synthetic_report(); report[field] = value
                with self.assertRaises(ValueError):
                    self.validate(report)

    def test_failed_relabeled_or_missing_controls_are_rejected(self):
        for field, value in (("status", "failed"), ("id", "unreviewed"), ("package", "different"),
                             ("from", "7.0.1"), ("to", "8.0.1"), ("profiles", []), ("negatives", []),
                             ("negatives", [receipts.CONTROLS["babel"]])):
            with self.subTest(field=field, value=value):
                report = self.synthetic_report(); report["cases"][0][field] = value
                with self.assertRaises(ValueError):
                    self.validate(report)

    def test_missing_and_relabelled_browser_binary_are_rejected(self):
        for mutation in ({}, {"name": "WebKit"}, {"binarySha256": "unknown"}):
            report = self.synthetic_report("angular")
            if not mutation:
                del report["cases"][0]["browser"]
            else:
                report["cases"][0]["browser"].update(mutation)
            with self.assertRaises(ValueError):
                self.validate(report)

    def test_duplicate_json_keys_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            receipts.read_json(b'{"schema": 1, "schema": 1}')

    def test_oversized_git_blob_is_refused_before_blob_read(self):
        listing = b"".join(b"100644 blob " + b"a" * 40 + b" 2000001\t" + receipts.PREFIX.encode()
                           + str(index).encode() + b".json\0" for index in range(41))
        with patch.object(receipts, "git", return_value=listing) as git:
            with self.assertRaisesRegex(ValueError, "byte bound"):
                receipts.source_inputs(receipts.ROOT, self.commit)
            self.assertEqual(1, git.call_count)

    def test_oversized_native_report_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for index in range(9):
                child = folder / str(index); child.mkdir()
                (child / "execution.json").write_bytes(b" " * 1_000_001)
            with self.assertRaisesRegex(ValueError, "Report exceeds byte bound"):
                receipts.verify(receipts.ROOT, folder, self.commit, 123456)

    def test_missing_or_duplicate_matrix_cases_are_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for i in range(8):
                child = folder / str(i); child.mkdir()
                (child / "execution.json").write_text(json.dumps(self.synthetic_report()))
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                receipts.verify(receipts.ROOT, folder, self.commit, 123456)
            (folder / "8").mkdir()
            (folder / "8/execution.json").write_text(json.dumps(self.synthetic_report()))
            with self.assertRaisesRegex(ValueError, "Duplicate knowledge case"):
                receipts.verify(receipts.ROOT, folder, self.commit, 123456)


if __name__ == "__main__":
    unittest.main()
