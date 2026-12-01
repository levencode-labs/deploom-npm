"""Do not run npm: prove fixture-selection boundaries before spawning it."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import install_precodex_fixtures as installer


class PreCodexInstallerSelectionTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((installer.ROOT / "cases.json").read_bytes())

    def test_literal_selected_paths_have_fixed_strict_arguments(self):
        arguments = installer.install_arguments("testing-library", self.manifest)
        self.assertEqual(len(arguments), 4)
        for command in arguments:
            self.assertEqual(command[:3], ["npm", "ci", "--prefix"])
            self.assertEqual(Path(command[3]).parent, installer.ROOT)
            self.assertTrue({"--ignore-scripts", "--engine-strict", "--strict-peer-deps"}.issubset(command))
        self.assertTrue(all("--omit=peer" in command for command in arguments[1:]))

    def test_unknown_case_cannot_spawn(self):
        with patch.object(installer.subprocess, "run") as run, patch.object(installer.subprocess, "check_output") as probe:
            with self.assertRaises(ValueError):
                installer.main(["../outside; npm publish"])
            run.assert_not_called(); probe.assert_not_called()

    def test_manifest_arm_traversal_and_extra_cases_are_rejected(self):
        for value in ("../outside", "tools", "angular-before --foreground-scripts", "/tmp/outside"):
            manifest = copy.deepcopy(self.manifest)
            manifest["cases"]["angular"]["arms"][0] = value
            with self.assertRaisesRegex(ValueError, "literal allowlist"):
                installer.install_arguments("angular", manifest)
        manifest = copy.deepcopy(self.manifest); manifest["cases"]["other"] = {}
        with self.assertRaisesRegex(ValueError, "complete retained"):
            installer.install_arguments("angular", manifest)

    def test_symlinked_arm_or_package_input_cannot_escape(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name) / "fixture"; root.mkdir()
            outside = Path(name) / "outside"; outside.mkdir()
            (root / "tools").symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "escapes"):
                installer.install_arguments("babel", self.manifest, root)
            (root / "tools").unlink(); (root / "tools").mkdir()
            (outside / "package.json").write_text("{}")
            (root / "tools/package.json").symlink_to(outside / "package.json")
            with self.assertRaisesRegex(ValueError, "regular retained"):
                installer.install_arguments("babel", self.manifest, root)


if __name__ == "__main__":
    unittest.main()
