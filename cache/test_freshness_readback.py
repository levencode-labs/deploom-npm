from unittest import TestCase

from freshness_readback import approved_editions, publication_identity, require_publication_identity


class FreshnessReadbackTests(TestCase):
    def setUp(self):
        self.window = {"issuedAt": 1_795_000_000, "expiresAt": 1_795_604_800}
        self.index = b"one signed edition at revision 71"
        self.approved = publication_identity(self.index, b"new-window", b"new-signature", self.window)

    def test_unchanged_index_and_current_older_window_cannot_attest_a_renewal(self):
        earlier = {field: instant - 60 for field, instant in self.window.items()}
        stale = publication_identity(self.index, b"earlier-window", b"earlier-signature", earlier)
        with self.assertRaisesRegex(ValueError, "PUBLISHED_FRESHNESS_CANDIDATE_MISMATCH: v2"):
            require_publication_identity("v2", self.approved, stale)
        require_publication_identity("v2", self.approved, self.approved)

    def test_matching_window_is_insufficient_without_exact_index_and_proof_bytes(self):
        for index, statement, signature in (
                (self.index + b" ", b"new-window", b"new-signature"),
                (self.index, b"new-window ", b"new-signature"),
                (self.index, b"new-window", b"other-signature")):
            with self.subTest(index=index, statement=statement, signature=signature):
                observed = publication_identity(index, statement, signature, self.window)
                with self.assertRaisesRegex(ValueError, "PUBLISHED_FRESHNESS_CANDIDATE_MISMATCH: v3"):
                    require_publication_identity("v3", self.approved, observed)
        for observed in (None, {"indexSha256": self.approved["indexSha256"]}):
            with self.assertRaisesRegex(ValueError, "PUBLISHED_FRESHNESS_CANDIDATE_MISMATCH"):
                require_publication_identity("v3", self.approved, observed)

    def test_exact_deployment_requires_same_head_approval_but_scheduled_checks_do_not(self):
        commit = "a" * 40
        candidate = {"schema": 1, "state": "SIGNED_CANDIDATE_NOT_YET_DEPLOYED", "sourceCommit": commit,
                     "v1": {"revision": 71}, "knowledge": {f"v{v}": {"revision": 71} for v in (2, 3)}}
        self.assertIsNone(approved_editions(None, commit, None))
        self.assertEqual(candidate["knowledge"], approved_editions(candidate, commit, 71))
        for report, source, revision in (
                (None, commit, 71), (candidate, "b" * 40, 71), (candidate, commit, 72), (candidate, commit, None)):
            with self.subTest(report=report, source=source, revision=revision):
                with self.assertRaisesRegex(ValueError, "SIGNED_FRESHNESS_CANDIDATE_REQUIRED_FOR_DEPLOYMENT"):
                    approved_editions(report, source, revision)
