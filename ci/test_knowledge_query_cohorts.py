"""Synthetic reader-response controls; not migration or signed-publication evidence."""
import unittest

import check_legacy_knowledge as checks


class KnowledgeQueryCohortTests(unittest.TestCase):
    def lookup(self, current, *, mutation=None):
        cases = checks.STAGE_B_CASES + (checks.PRECODEX_CASES if current else ())
        def find(package, before, after, *, manager):
            case = next(row for row in cases if row[:3] == (package, before, after))
            supported = ("npm", "yarn", "pnpm") if current and case[3] == "stageb-typescript6-composite-workspace" else case[4]
            card = {"id": case[3], "package": package, "matchStrength": "verified-exact-transition",
                    "authority": "ADVISORY_ONLY", "requiresProjectVerification": True,
                    "evidence": {"claim": {"package": package, "from": before, "to": after}},
                    "evidenceScope": {"level": "fixture-behavior", "archiveStatus": "UNKNOWN",
                                      "projectStatus": "UNKNOWN", "conditionsRequired": True}}
            hit = {"ok": True, "snapshotSource": "verified-pages", "snapshotSchema": 3,
                   "authority": "ADVISORY_ONLY", "recipes": [], "status": "found" if manager in supported else "no-matching-record",
                   "knowledge": [card] if manager in supported else []}
            if mutation:
                mutation(hit, card, manager, supported)
            return hit
        return find

    def test_historical_and_current_cohorts_are_separate(self):
        old = checks.check_stage_b_queries(self.lookup(False), 3)
        current = checks.check_current_corpus_queries(self.lookup(True), 3)
        self.assertEqual((5, 9, 6), (old["records"], old["exactQueries"], old["unsupportedManagerQueries"]))
        self.assertEqual((14, 20, 22), (current["records"], current["exactQueries"], current["unsupportedManagerQueries"]))

    def test_partial_new_corpus_is_rejected(self):
        self.assertFalse(checks.uses_current_contracts([{"id": row[3]} for row in checks.STAGE_B_CASES]))
        rows = [{"id": row[3]} for row in checks.PRECODEX_CASES]
        self.assertTrue(checks.uses_current_contracts(rows))
        with self.assertRaises(AssertionError):
            checks.uses_current_contracts(rows[:-1])

    def test_partial_receiving_wave_cannot_look_like_the_historical_corpus(self):
        self.assertIsNone(checks.check_receiving_queries(None, 3, [{"id": "historical"}]))
        with self.assertRaisesRegex(AssertionError, "Incomplete receiving-project cohort"):
            checks.check_receiving_queries(None, 3, [{"id": case[3]} for case in checks.RECEIVING_CASES[:-1]])

    def test_missing_record_scope_downgrade_and_unsupported_manager_are_rejected(self):
        def omit(hit, card, manager, supported):
            if card["id"].startswith("precodex-"):
                hit["knowledge"] = []
        def downgrade(hit, card, manager, supported):
            card["evidenceScope"]["level"] = "module-load"
        def overclaim(hit, card, manager, supported):
            if manager not in supported:
                hit.update(status="found", knowledge=[card])
        for mutation in (omit, downgrade, overclaim):
            with self.subTest(mutation=mutation.__name__), self.assertRaises(AssertionError):
                checks.check_current_corpus_queries(self.lookup(True, mutation=mutation), 3)


if __name__ == "__main__":
    unittest.main()
