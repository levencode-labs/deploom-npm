"""Offline checks for the post-deploy and scheduled public reader."""
from copy import deepcopy
from hashlib import sha256
import unittest
import json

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


class RefreshDiagnosticsTests(unittest.TestCase):
    def run_reader(self, result, failure=None):
        import contextlib
        from types import SimpleNamespace
        from unittest.mock import Mock
        from verify_typed_edition import refresh_published

        raw = {'secret': 'private/path?token=redacted'}
        safe = {'authority': 'OPERATIONAL_HISTORY_ONLY', 'events': []}
        if failure is not None:
            safe['failure'] = failure
        diagnostics = SimpleNamespace(capture=lambda: contextlib.nullcontext(raw),
                                      projection=Mock(return_value=safe))
        read = Mock(return_value=result)
        if result is True:
            self.assertIsNone(refresh_published('root', read, diagnostics))
        else:
            with self.assertRaisesRegex(ValueError, 'Published v4 refresh failed') as raised:
                refresh_published('root', read, diagnostics)
            self.assertNotIn('private/path', str(raised.exception))
            report = json.loads(str(raised.exception).split('failed ', 1)[1])
            self.assertEqual(report['stage'], 'published-v4-refresh')
            self.assertEqual(report['observations'], safe)
            diagnostics.projection.assert_called_once_with(raw)
        read.assert_called_once_with('root')

    def test_only_projected_failure_is_reported_without_repeating_the_gate(self):
        for failure in (None, {'category': 'TRANSPORT_FAILURE', 'mechanism': 'HTTP_ERROR', 'httpStatus': 503},
                        {'category': 'VERIFIER_REJECTED', 'mechanism': 'KNOWLEDGE_FRESHNESS_EXPIRED'}):
            with self.subTest(failure=failure):
                self.run_reader(False, failure)

    def test_success_adds_no_data_to_the_compared_receipt(self):
        self.run_reader(True)
