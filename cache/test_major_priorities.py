"""Synthetic accounting and input-tamper tests, not migration evidence."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import major_priorities as priorities


class MajorPriorityAccountingTests(unittest.TestCase):
    def row(self, identity, source, target, level):
        return {"id": identity, "package": "example", "verifiedTransitions": [{"from": source, "to": target}],
                "evidenceScope": {"level": level}, "evidence": {"source": "https://example.invalid/synthetic"}}

    def summary(self, rows):
        return priorities.summarize({"example": {"repositories": {"one", "two"}, "majors": {1: {"one"}, 2: {"two"}}}},
                                    rows, {"schema": 1, "packages": [{"package": "example", "nextCase": "Synthetic"}]})

    def test_only_reviewed_adjacent_declared_major_evidence_counts(self):
        rows = [self.row("metadata", "1.0.0", "2.0.0", "source-pinned-metadata"),
                self.row("inspection", "1.0.0", "2.0.0", "source-inspection"),
                self.row("jump", "1.0.0", "3.0.0", "fixture-behavior"),
                self.row("nearby", "1.0.0", "1.1.0", "fixture-behavior"),
                self.row("outside", "2.0.0", "3.0.0", "typecheck")]
        self.assertEqual(self.summary(rows)["gaps"], ["example"])

    def test_module_load_is_visible_but_not_behavior(self):
        value = self.summary([self.row("load", "1.0.0", "2.0.0", "module-load")])
        self.assertEqual((value["covered"], value["strongEvidence"]), (1, 0))
        self.assertEqual(value["moduleLoadOnly"], ["example"])

    def test_many_records_count_one_package_and_preserve_provenance(self):
        value = self.summary([self.row("one", "1.0.0", "2.0.0", "module-load"),
                              self.row("two", "1.0.1", "2.0.1", "fixture-behavior")])
        self.assertEqual((value["covered"], value["strongEvidence"]), (1, 1))
        self.assertEqual(value["packages"][0]["evidence"][0]["recordId"], "two")
        self.assertEqual(len(value["packages"][0]["evidence"]), 2)

    def snapshot(self, root):
        raw = json.dumps({"dependencies": {"example": "^1.0.0", "catalog": "catalog:"},
                          "devDependencies": {"example": "2.0.0", "range": ">=1 <3"}}).encode()
        url = "https://github.com/synthetic/example/blob/" + "a" * 40 + "/package.json"
        (root / priorities.INDEX).parent.mkdir(parents=True)
        (root / priorities.INDEX).write_text(f"| synthetic | [package]({url}) | fixture |\n")
        folder = root / priorities.SNAPSHOTS
        folder.mkdir()
        (folder / "example.json").write_bytes(raw)
        catalog = {"schema": 1, "indexSource": priorities.INDEX, "entries": [{"url": url, "path": "example.json",
                   "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}]}
        (folder / "manifest.json").write_text(json.dumps(catalog))
        return catalog

    def test_manifest_adoption_deduplicates_and_keeps_ambiguous_ranges_unknown(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); self.snapshot(root)
            packages, sample = priorities.adoption(root)
            self.assertEqual(sample["repositories"], 1)
            self.assertEqual(packages["example"]["repositories"], {"synthetic/example"})
            self.assertEqual(set(packages["example"]["majors"]), {1, 2})
            self.assertFalse(packages["catalog"]["majors"])
            self.assertFalse(packages["range"]["majors"])

    def test_tampered_snapshot_or_changed_index_cannot_regenerate_counts(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); self.snapshot(root)
            file = root / priorities.SNAPSHOTS / "example.json"
            original = file.read_bytes(); file.write_bytes(original + b" ")
            with self.assertRaisesRegex(ValueError, "bytes changed"):
                priorities.adoption(root)
            file.write_bytes(original)
            (root / priorities.INDEX).write_text("")
            with self.assertRaisesRegex(ValueError, "manifest set differ"):
                priorities.adoption(root)

    def test_snapshot_path_cannot_escape_retained_directory(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); catalog = self.snapshot(root)
            catalog["entries"][0]["path"] = "../example.json"
            (root / priorities.SNAPSHOTS / "manifest.json").write_text(json.dumps(catalog))
            with self.assertRaisesRegex(ValueError, "manifest path"):
                priorities.adoption(root)


if __name__ == "__main__":
    unittest.main()
