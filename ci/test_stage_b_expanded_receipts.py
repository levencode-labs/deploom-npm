"""Tamper controls for the expanded environment evidence transport."""
import copy
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import stage_b_expanded_receipts as receipts


class ExpandedTransportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "source"
        self.root.mkdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        for suite, directory in receipts.SUITES.items():
            target = self.root / directory
            names = ["check.cjs", "package-lock.json"]
            if suite == "react-ui":
                names += ["diagnostics.cjs"]
            if suite == "typescript-workspaces":
                names += ["workspace/package-lock.json", "workspace/pnpm-lock.yaml", "workspace/yarn.lock",
                          "tools/package-lock.json"]
            for name in names:
                path = target / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"Synthetic transport-test input, not migration evidence.\n")
        for name in receipts.VERIFICATION_PATHS:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"# Synthetic verifier/workflow input.\n")
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(["git", "-c", "user.name=Receipt Test", "-c", "user.email=receipt@example.invalid",
                        "commit", "-qm", "Synthetic transport inputs"], cwd=self.root, check=True)
        self.commit = receipts.git(self.root, "rev-parse", "HEAD").decode().strip()
        self.artifacts = Path(self.temporary.name) / "artifacts"
        self.paths = {}
        for key in sorted(receipts.EXPECTED):
            folder = self.artifacts / "-".join(key)
            folder.mkdir(parents=True)
            report = folder / "execution.json"
            report.write_bytes(receipts.canonical(self.synthetic_report(key)))
            output = folder / "receipt.json"
            self.capture(key, report, output)
            self.paths[key] = output

    def capture(self, key, report, output):
        _, runner, _, _ = key
        system, _, arch, image = receipts.RUNNERS[runner]
        with patch.object(receipts, "node_version", return_value=receipts.NODE), \
             patch.object(receipts.platform, "system", return_value=system), \
             patch.object(receipts.platform, "machine", return_value=arch), \
             patch.dict(os.environ, {"GITHUB_RUN_ID": "42", "GITHUB_RUN_ATTEMPT": "1",
                                     "ImageOS": image, "ImageVersion": "20261201.1.0"}), \
             redirect_stdout(StringIO()):
            return receipts.capture(self.root, key, report, output)

    def synthetic_report(self, key):
        suite, runner, manager, browser = key
        version, mode = receipts.MANAGER_TOOLS[manager]
        prefix = receipts.SUITES[suite] + "/"
        inputs = [{"path": row["path"][len(prefix):], "bytes": row["bytes"], "sha256": row["sha256"]}
                  for row in receipts.input_manifest(self.root, self.commit, suite)]
        hashes = {row["path"]: row["sha256"] for row in inputs}
        _, node_platform, arch, _ = receipts.RUNNERS[runner]
        runtime = {"node": receipts.NODE, "platform": node_platform, "arch": arch}
        report = {"testOnly": True, "status": "passed", "inputs": inputs, "manager": manager}
        if suite == "package-managers":
            report.update(schemaVersion=1, runtime={**runtime, "node": receipts.NODE[1:]}, results=[{
                "manager": manager, "managerVersion": version, "mode": mode, "status": "passed",
                "cases": [{"package": name, "from": before, "to": after, "baseline": "passed", "fixed": "passed",
                           "revertedFixNegative": "passed", "invalidInputNegative": "passed"}
                          for name, before, after in receipts.MANAGER_CASES]}])
        elif suite == "typescript-workspaces":
            lock = "workspace/" + {"npm": "package-lock.json", "pnpm": "pnpm-lock.yaml", "yarn": "yarn.lock"}[manager]
            report.update(schema=2, fixture="stageb-typescript-workspaces",
                          toolchain={**runtime, "manager": manager, "managerVersion": version, "mode": mode},
                          fixtureSha256=hashes["check.cjs"], toolchainLockSha256=hashes["package-lock.json"],
                          workspaceLockSha256=hashes[lock], workspaceLockPath=lock,
                          managerToolsLockSha256=hashes["tools/package-lock.json"],
                          cases=[{"id": name, "expected": outcome, "build": {"exit": 0 if outcome == "pass" else 1},
                                  **({"accepted": False, "emittedJsUnchanged": True} if name == "stale-js-cannot-prove-build" else {})}
                                 for name, outcome in receipts.WORKSPACE_CASES.items()])
        else:
            distribution, revision, version = receipts.BROWSERS[browser]
            report.update(schema=2, fixture="stageb-react-ui", **runtime, browser=browser,
                          tools={"browserDistribution": distribution, "browserRevision": revision, "browser": version,
                                 "playwright": "1.56.1", "esbuild": "0.25.10", "browserBinarySha256": "a" * 64,
                                 "browserLaunchFileSha256": "b" * 64},
                          results=[{"variant": name.split(":")[0], "viewport": name.split(":")[1],
                                    "keyboardInputAndTabOrder": "passed", "horizontalOverflow": False, "externalRequests": 0}
                                   for name in sorted(receipts.expected_cases(suite, browser))])
            if browser == "webkit":
                report["keyboardNavigation"] = {"scope": "application", "domain": "org.webkit.Playwright",
                                                "key": "AppleKeyboardUIMode", "value": 2, "observation": "defaults-read"}
        return report

    def verify(self):
        return receipts.verify(self.root, self.artifacts, self.commit, 42)

    def reject_report(self, key, mutation, message):
        path = self.paths[key]
        execution = path.parent / "execution.json"
        original_receipt, original_report = path.read_bytes(), execution.read_bytes()
        row, report = json.loads(original_receipt), json.loads(original_report)
        mutation(report)
        raw = receipts.canonical(report)
        row["execution"].update(bytes=len(raw), sha256=receipts.sha256(raw))
        execution.write_bytes(raw)
        path.write_bytes(receipts.canonical(row))
        try:
            with self.assertRaisesRegex(ValueError, message):
                self.verify()
            with self.assertRaisesRegex(ValueError, message):
                self.capture(key, execution, path)
        finally:
            path.write_bytes(original_receipt)
            execution.write_bytes(original_report)

    def test_exact_matrix_has_twenty_legs_and_104_scenarios(self):
        result = self.verify()
        self.assertEqual(result["requiredLegs"], 20)
        self.assertEqual(result["scenarioExecutions"], 104)
        self.paths[("react-ui", "macos-15", "npm", "webkit")].unlink()
        with self.assertRaisesRegex(ValueError, "Incomplete Stage B expanded"):
            self.verify()

    def test_browser_cannot_be_relabelled_or_scenarios_dropped(self):
        key = ("react-ui", "ubuntu-22.04", "npm", "firefox")
        self.reject_report(key, lambda row: row.update(browser="chromium"), "browser identity")
        self.reject_report(key, lambda row: row["results"].pop(), "Scenario set")
        self.reject_report(key, lambda row: row["tools"].update(browserRevision="0"), "Browser toolchain")

    def test_workspace_manager_lock_and_stale_output_control_are_bound(self):
        key = ("typescript-workspaces", "windows-2025-vs2026", "yarn", "none")
        self.reject_report(key, lambda row: row.update(manager="pnpm"), "Manager toolchain")
        self.reject_report(key, lambda row: row.update(workspaceLockSha256="c" * 64), "input binding")
        self.reject_report(key, lambda row: next(case for case in row["cases"] if case["id"] == "stale-js-cannot-prove-build").update(accepted=True), "Stale output")

    def test_webkit_native_keyboard_profile_and_failure_are_bound(self):
        key = ("react-ui", "macos-15", "npm", "webkit")
        self.reject_report(key, lambda row: row.pop("keyboardNavigation"), "keyboard navigation binding")
        for field, value in [("value", 0), ("value", "2"), ("value", 2.0), ("scope", "global"), ("domain", "com.apple.Safari"),
                             ("observation", "assumed")]:
            with self.subTest(field=field, value=value):
                self.reject_report(key, lambda row: row["keyboardNavigation"].update({field: value}), "keyboard navigation binding")
        self.reject_report(key, lambda row: row.update(status="failed", outcome="failed"), "Execution report did not pass")
        self.reject_report(key, lambda row: row.update(inputs=[item for item in row["inputs"] if item["path"] != "diagnostics.cjs"]),
                           "Required input binding missing")

    def test_original_negative_controls_are_still_required(self):
        key = ("package-managers", "macos-15", "pnpm", "none")
        self.reject_report(key, lambda row: row["results"][0]["cases"][0].update(revertedFixNegative="skipped"), "negative control")

    def test_macos_architecture_and_runner_image_cannot_be_relabelled(self):
        key = ("react-ui", "macos-15", "npm", "webkit")
        self.reject_report(key, lambda row: row.update(arch="x64"), "runtime identity")
        path = self.paths[key]
        row = json.loads(path.read_bytes())
        row["runtime"]["imageOS"] = "ubuntu22"
        path.write_bytes(receipts.canonical(row))
        with self.assertRaisesRegex(ValueError, "Runner image identity"):
            self.verify()

    def test_verifier_and_workflow_bindings_cannot_be_substituted(self):
        path = next(iter(self.paths.values()))
        row = json.loads(path.read_bytes())
        row["verificationInputs"][0]["sha256"] = "c" * 64
        row["verificationInputsSha256"] = receipts.sha256(receipts.canonical(row["verificationInputs"]))
        path.write_bytes(receipts.canonical(row))
        with self.assertRaisesRegex(ValueError, "Verification input binding changed"):
            self.verify()

    def test_report_tamper_source_run_and_duplicate_remain_rejected(self):
        path = next(iter(self.paths.values()))
        original = path.read_bytes()
        for field, value, message in [("sourceCommit", "a" * 40, "another source"),
                                      ("schema", 1, "legacy receipt")]:
            row = json.loads(original)
            row[field] = value
            path.write_bytes(receipts.canonical(row))
            with self.assertRaisesRegex(ValueError, message):
                self.verify()
        row = json.loads(original)
        row["workflow"]["runId"] = 43
        path.write_bytes(receipts.canonical(row))
        with self.assertRaisesRegex(ValueError, "another CI run"):
            self.verify()
        path.write_bytes(original)
        duplicate = self.artifacts / "duplicate"
        duplicate.mkdir()
        (duplicate / "receipt.json").write_bytes(original)
        (duplicate / "execution.json").write_bytes((path.parent / "execution.json").read_bytes())
        with self.assertRaisesRegex(ValueError, "duplicate matrix leg"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
