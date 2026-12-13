"""Run from the public npm repository root using the installed MCP reader."""
from hashlib import sha256
import json
from pathlib import Path
import unittest

import prepare as p
from deploom_mcp.knowledge_contract_v2 import projection, validate_record
from deploom_mcp.knowledge_predicates import validate
from deploom_mcp.knowledge_recommendations import applicability

PIN = "3e5a7f8be80900bd918699d4e3770d0b2501485a"


class PublishedDeclarationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        payload = json.loads((Path(p.FIXTURE) / "contracts.json").read_bytes())
        evidence = json.loads((Path(p.FIXTURE) / "evidence.json").read_bytes())
        digest = sha256(Path(p.CHECK).read_bytes()).hexdigest()
        if digest != evidence["fixtureSha256"]:
            raise ValueError("fixture changed")
        url = f"https://github.com/levencode-labs/deploom-npm/blob/{PIN}/{p.CHECK}"
        cls.rows = []
        for row, claim in zip(payload["contracts"], evidence["claims"], strict=True):
            record, rules = p.make_record(row, claim, url, digest)
            validate_record(record)
            validate(rules, len(record["conditions"]))
            card = projection({**record, "schema": 3, "applicability": rules}, "verified-exact-transition")
            card["packageManagers"] = record["packageManagers"]
            cls.rows.append((row, card))

    def test_claim_scope_and_output(self):
        self.assertEqual(len(self.rows), 158)
        self.assertEqual(len({card["id"] for row, card in self.rows}), 158)
        for row, card in self.rows:
            with self.subTest(record=card["id"]):
                self.assertTrue(card["requiresProjectVerification"])
                self.assertEqual(card["authority"], "ADVISORY_ONLY")
                self.assertEqual(card["evidence"]["claim"]["check"], "test")
                key = f"{row['property']}.{row['dependency']}"
                expected = f"{row['package']}@{row['to']}"
                dep = row["dependency"] if row["property"] != "engines" else "engines.node"
                self.assertIn(key, card["summary"])
                self.assertIn(expected, card["title"])
                self.assertIn(expected, card["actions"][0])
                self.assertIn(f"{dep} {row['target']}", card["actions"][0])
                self.assertIn(key, card["verification"][1])
                self.assertIn(row["from"], card["summary"])
                if row["targetOptional"]:
                    self.assertIn("optional peer", card["title"])
                    self.assertIn("unused optional peer absent", card["actions"][0])

    def test_observed_profiles_and_counterexamples(self):
        for row, card in self.rows:
            name, old, new = row["package"], row["from"], row["to"]
            for mode in p.PROFILES:
                manager = mode.split("-")[0]
                query = dict(package=name, from_version=old, to_version=new, package_manager=manager)
                observed = dict(status="OBSERVED", manager=manager, managerMode=mode,
                                dependencies={name: [dict(workspace=".", version=old)]},
                                _declarations={name: ("devDependencies", old)})
                def status(**changes):
                    return applicability(card, query, {**observed, **changes})["status"]
                with self.subTest(record=card["id"], profile=mode):
                    self.assertEqual(status(), "APPLICABLE")
                    self.assertEqual(status(dependencies={name: [dict(workspace=".", version=new)]}), "NOT_APPLICABLE")
                    other = "npm" if manager != "npm" else "pnpm"
                    self.assertEqual(status(manager=other, managerMode=other), "NOT_APPLICABLE")
                    self.assertEqual(status(dependencies={}), "UNKNOWN")
                    self.assertEqual(status(_resolutionPolicy={name: "RESOLUTION_OVERRIDE"}), "UNKNOWN")
                    self.assertEqual(status(_declarations={}), "UNKNOWN")
                    if manager == "yarn":
                        self.assertEqual(status(managerMode="yarn-berry"), "UNKNOWN")
                    clue = {**card, "matchStrength": "major-line-candidate"}
                    self.assertEqual(applicability(clue, query, observed)["status"], "UNKNOWN")
                    wrong = {**query, "to_version": old}
                    self.assertEqual(applicability(card, wrong, observed)["status"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
