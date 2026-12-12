"""Offline checks for the post-deploy and scheduled public reader."""
from copy import deepcopy
from hashlib import sha256
import unittest

from verify_typed_edition import published_revision


class PublishedRevisionTests(unittest.TestCase):
    def setUp(self):
        self.identity = {'wheelSha256': 'b' * 64}
        self.v2 = b'{"records":[{"id":"one"}]}'
        self.v3 = b'{"records":[{"id":"one","scope":"test"}]}'
        verified = dict(signatureVerified=True, revision=106)
        self.baseline = dict(
            installedRuntime=dict(self.identity), aggregateRefresh=dict(status='READY'),
            knowledge=dict(reviewedRecordParity=True, v1=dict(verified),
                           v2=dict(verified, records=1, sourceSha256=sha256(self.v2).hexdigest()),
                           v3=dict(verified, records=1, sourceSha256=sha256(self.v3).hexdigest())))

    def test_unrelated_main_commits_do_not_invent_a_deployment(self):
        for head in (106, 109):
            self.assertEqual(published_revision(self.baseline, self.identity, head, self.v2, self.v3), 106)

    def test_future_revision_is_rejected(self):
        with self.assertRaises(ValueError):
            published_revision(self.baseline, self.identity, 105, self.v2, self.v3)

    def test_changed_inputs_are_rejected_before_public_v4_refresh(self):
        for field, value in (
            ('installedRuntime.wheelSha256', 'a' * 64), ('aggregateRefresh.status', 'PARTIAL'),
            ('knowledge.reviewedRecordParity', False), ('knowledge.v1.revision', True),
            ('knowledge.v1.signatureVerified', False), ('knowledge.v2.signatureVerified', 1),
            ('knowledge.v3.signatureVerified', False), ('knowledge.v2.revision', 105),
            ('knowledge.v3.revision', 107), ('knowledge.v2.records', 2), ('knowledge.v3.records', 0),
            ('knowledge.v3.sourceSha256', 'c' * 64), ('knowledge.v2.sourceSha256', 'd' * 64)
        ):
            with self.subTest(field=field):
                receipt = deepcopy(self.baseline)
                obj = receipt
                *path, key = field.split('.')
                for part in path:
                    obj = obj[part]
                obj[key] = value
                with self.assertRaises(ValueError):
                    published_revision(receipt, self.identity, 109, self.v2, self.v3)
