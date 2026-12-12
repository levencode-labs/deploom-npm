"""Offline controls. Synthetic .33 observations never leave the temporary directory."""
import base64
import contextlib
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fetch_published_wave2 as replay
from read_components import Mismatch, sha


class WaveTwoReplayTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.old = replay.pair.stage
        self.wave = replay.wave
        self.current = sha(b"synthetic npm wave two commit")[:40]
        self.enterContext(patch.object(replay, "CURRENT", self.current))
        self.receipt = self.root / "synthetic.json"
        self.enterContext(patch.object(replay, "RECEIPT", self.receipt))
        self.report = json.loads(replay.pair.SECOND.read_bytes())
        self.enterContext(patch.dict(replay.PUBLICATIONS, {"0.2.33": (sha(b"synthetic tag")[:40], 123)}))
        self.report.update(commit=self.current, version="0.2.33", tag="npm-v0.2.33",
                           run=replay.REPO_URL + "/actions/runs/123",
                           tagObject=sha(b"synthetic tag")[:40], distTags={"latest": "0.2.33"},
                           registryTarball="https://registry.npmjs.org/@levencode/deploom/-/deploom-0.2.33.tgz",
                           release=replay.REPO_URL + "/releases/tag/npm-v0.2.33",
                           mcpReleaseRun=f"https://github.com/levencode-labs/deploom-mcp/actions/runs/{self.wave.RELEASE_RUN}",
                           embeddedManifestSha256=replay.MCP["wave2"][1], skillBundleSha256=self.wave.SKILL_SHA)
        self.report["mcp"].update(version=self.wave.MCP_VERSION, tag="v" + self.wave.MCP_VERSION,
                                  url=self.wave.RELEASE_URL, sha256=self.wave.RELEASE_WHEEL_SHA,
                                  commit=self.wave.MCP_HEAD, coreRevision=self.wave.CORE_HEAD)
        for row in self.report["archives"].values():
            row["name"] = row["name"].replace("0.2.32", "0.2.33")
            self.set_bytes(row)
        self.report["registrySha256"] = self.report["archives"]["win32-x64"]["sha256"]
        self.report["integrity"] = self.report["archives"]["win32-x64"]["integrity"]
        self.save()
        self.get = self.enterContext(patch.object(replay, "get", side_effect=AssertionError("wheel network")))
        self.archive_get = self.enterContext(patch.object(replay.pair, "get", side_effect=AssertionError("archive network")))

    def save(self):
        self.receipt.write_text(json.dumps(self.report))

    @staticmethod
    def set_bytes(row):
        data = row["name"].encode()
        row.update(bytes=len(data), sha256=sha(data),
                   integrity="sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode())
        return data

    def test_stage_modules_do_not_alias(self):
        self.assertIsNot(self.wave, self.old)
        self.assertEqual((self.old.PREVIOUS, self.old.NPM_VERSION, self.old.MCP_VERSION), ("0.2.31", "0.2.32", "0.2.35"))
        self.assertEqual((self.wave.PREVIOUS, self.wave.NPM_VERSION, self.wave.MCP_VERSION), ("0.2.32", "0.2.33", "0.2.36"))

    def test_reject_unsigned_wrong_release_or_wrong_reader_before_network(self):
        for field, value in [("commit", replay.pair.COMMIT), ("tag", "npm-v0.2.32"), ("status", "BLOCKED"),
                             ("tagObject", replay.PUBLICATIONS["0.2.32"][0]),
                             ("run", replay.REPO_URL + "/actions/runs/48626992812"),
                             ("provenanceVerified", 1), ("releaseOnMain", False), ("hostImmutable", False),
                             ("distTags", {"latest": "0.2.32"}), ("archives", {}),
                             ("mcpReleaseRun", "wrong"), ("skillBundleSha256", self.old.SKILL_SHA),
                             ("embeddedManifestSha256", replay.MCP["wave1"][1]),
                             ("mcp", json.loads(replay.pair.SECOND.read_bytes())["mcp"])]:
            with self.subTest(field=field), patch.dict(self.report, {field: value}):
                self.save()
                with self.assertRaises(Mismatch):
                    replay.expected_inputs("linux-x64")
        self.save()
        with patch.object(replay, "CURRENT", ""), self.assertRaisesRegex(Mismatch, "UNPINNED_RELEASE"):
            replay.expected_inputs("linux-x64")
        with patch.dict(self.wave.PREVIOUS_ARCHIVES, {"unexpected": ""}), self.assertRaisesRegex(Mismatch, "PREVIOUS_ARCHIVES"):
            replay.expected_inputs("linux-x64")
        self.get.assert_not_called()
        self.archive_get.assert_not_called()

    def test_wrong_runner_or_wrong_archive_never_gets_an_input_receipt(self):
        out = self.root / "pair"
        with patch.object(replay.sys, "platform", "linux"), patch.object(replay.platform, "machine", return_value="x86_64"):
            with self.assertRaisesRegex(Mismatch, "RUNNER_TARGET"):
                replay.fetch("linux-arm64", out)
            self.archive_get.assert_not_called()
            self.archive_get.side_effect = [b"wrong archive"]
            with self.assertRaisesRegex(Mismatch, "ARCHIVE_HASH"):
                replay.fetch("linux-x64", out)
        self.assertFalse((out / "inputs.json").exists())
        self.get.assert_not_called()

    def test_real_archive_checks_run_before_the_published_wheel_gate(self):
        target = "linux-x64"
        old = json.loads(replay.pair.SECOND.read_bytes())
        old_bytes = self.set_bytes(old["archives"][target])
        new_bytes = self.report["archives"][target]["name"].encode()
        previous = self.root / "old.json"
        previous.write_text(json.dumps(old))
        self.archive_get.side_effect = [old_bytes, new_bytes] * 2
        self.get.side_effect = [b"not a wheel"] * 2
        out = self.root / "pair"
        self.enterContext(patch.object(replay.pair, "SECOND", previous))
        self.enterContext(patch.dict(self.wave.PREVIOUS_ARCHIVES, {old_bytes.decode(): sha(old_bytes)}))
        self.enterContext(patch.object(replay.sys, "platform", "linux"))
        self.enterContext(patch.object(replay.platform, "machine", return_value="x86_64"))
        with self.assertRaisesRegex(ValueError, "wheel name or digest"):
            replay.fetch(target, out)
        self.assertFalse((out / "inputs.json").exists())
        self.get.assert_called_once_with(self.wave.RELEASE_URL, 32 * replay.MIB, "WHEEL")
        success = self.root / "verified"
        charge = self.wave.charge
        with patch.object(self.wave, "verify_wheel") as gate, patch.object(
                self.wave, "charge", side_effect=lambda path: self.wave.RELEASE_WHEEL_SHA
                if path.name == self.wave.WHEEL_NAME else charge(path)):
            replay.fetch(target, success)
        gate.assert_called_once_with(success / self.wave.WHEEL_NAME, published=True)
        self.assertEqual(json.loads((success / "inputs.json").read_bytes()), replay.expected_inputs(target))

    def fixture(self, target):
        stored = replay.pair.SECOND.parent / "replay" / target / "receipt.json"
        result = json.loads(stored.read_bytes())
        result["candidateRuntime"].update(self.wave.wheel_identity(True), installedArchiveFilesVerified=324)
        result["lifecycle"] = {step: [self.old.MCP_VERSION, self.old.CORE_HEAD]
                               for step in ("previous", "recovery", "rollback")}
        result["lifecycle"]["updated"] = [self.wave.MCP_VERSION, self.wave.CORE_HEAD]
        folder = self.root / target
        (folder / "lifecycle").mkdir(parents=True)
        inputs = replay.expected_inputs(target)
        self.assertEqual(len(inputs["sha256"]), 3)
        self.assertEqual(inputs["current"], self.current)
        self.assertEqual(inputs["previous"], replay.pair.COMMIT)
        (folder / "inputs.json").write_text(json.dumps(inputs))
        (folder / "lifecycle/receipt.json").write_text(json.dumps(result))
        return folder, result

    def test_all_four_platforms_replay_without_network(self):
        self.assertEqual(set(replay.BOUNDARY), replay.PLATFORMS)
        for target in sorted(replay.PLATFORMS):
            with self.subTest(target=target):
                folder, _ = self.fixture(target)
                replay.verify(target, folder)
        self.get.assert_not_called()
        self.archive_get.assert_not_called()

    def test_wrong_receipts_are_rejected(self):
        target = "linux-x64"
        folder, original = self.fixture(target)
        for keys, bad in [(("egressBoundary",), "proxy-observed"), (("proxyObservedRequests",), ["request"]),
                          (("lifecycle", "rollback"), original["lifecycle"]["updated"]),
                          (("candidateRuntime", "wheelSha256"), self.old.RELEASE_WHEEL_SHA),
                          (("candidateRuntime", "sourceImportsAllowed"), True),
                          (("candidateRuntime", "installedArchiveFilesVerified"), 315),
                          (("corruption", "changedInstalledBytesRejectedAtSetup"), False),
                          (("installedKnowledgeModes", "offline", "results"), []),
                          (("installedKnowledgeModes", "mirror-only", "snapshotSource"), "verified-pages"),
                          (("installedKnowledgeModes", "mirror-only", "results", 0, "matchingCount"), 1),
                          (("installedKnowledgeModes", "private", "signed", "snapshotSource"), "verified-pages"),
                          (("installedKnowledgeModes", "private", "signed", "snapshotSha256"), "f" * 64),
                          (("installedKnowledgeModes", "private", "signed", "matchingCount"), 0),
                          (("installedKnowledgeModes", "private", "signed", "matchingCount"), True),
                          (("installedKnowledgeModes", "private", "withoutOptIn", "matchingCount"), 1),
                          (("installedKnowledgeModes", "private", "wrongDigest", "snapshotSha256"), "a" * 64),
                          (("installedKnowledgeModes", "private", "wrongDigest", "status"), "found")]:
            result = deepcopy(original)
            row = result
            for key in keys[:-1]:
                row = row[key]
            row[keys[-1]] = bad
            (folder / "lifecycle/receipt.json").write_text(json.dumps(result))
            with self.subTest(keys=keys), self.assertRaises(Mismatch):
                replay.verify(target, folder)
        (folder / "lifecycle/receipt.json").write_text(json.dumps(original))
        (folder / "inputs.json").write_text(json.dumps(replay.expected_inputs("darwin-arm64")))
        with self.assertRaisesRegex(Mismatch, "REPLAY_INPUTS"):
            replay.verify(target, folder)


if __name__ == "__main__":
    unittest.main()
