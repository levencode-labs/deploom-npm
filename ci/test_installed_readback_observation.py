"""Exercise the observer through the actual installed signed-reader rejection."""
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from verify_typed_edition import refresh_published
from deploom_mcp import shared_records_v4, source_diagnostics

from deploom_mcp import public_cache, shared_records, shared_records_v2, shared_records_v3
from public_data_observations import ReadbackObservation


class InstalledObservationTests(unittest.TestCase):
    def test_v4_rejection_preserves_terminal_reason_and_never_activates(self):
        def read(url, limit):
            if url.endswith('index.json'):
                return b'{}', None
            self.assertTrue(url.endswith('index.sig'))
            return bytes(64), None

        def unavailable(url, limit):
            for _ in range(12):
                source_diagnostics.observe(url + '?secret=private', http_status=200)
            raise HTTPError(url + '?secret=private', 503, 'private', {}, io.BytesIO(b'private'))

        for fetch, reason in ((read, 'SIGNATURE_INVALID'), (unavailable, 'HTTP_ERROR')):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                with self.assertRaises(ValueError) as error:
                    refresh_published(root, lambda folder: shared_records_v4.refresh(folder, fetch),
                                      source_diagnostics)
                message = str(error.exception)
                self.assertNotIn('private', message)
                self.assertNotIn('https://', message)
                report = json.loads(message.split('failed ', 1)[1])['observations']
                self.assertEqual(report['failure']['mechanism'], reason)
                if reason == 'HTTP_ERROR':
                    self.assertEqual(report['failure']['httpStatus'], 503)
                    self.assertTrue(report['truncated'])
                    self.assertEqual(len(report['events']), source_diagnostics.MAX_EVENTS)
                with closing(sqlite3.connect(root / shared_records_v4.DB)) as db:
                    self.assertEqual(db.execute('SELECT COUNT(*) FROM edition').fetchone()[0], 0)

    def test_real_v3_reader_retains_invalid_signature_and_still_refuses_activation(self):
        observer = ReadbackObservation(public_cache, shared_records, shared_records_v2)
        requests = []
        def fetch(url, limit, etag=None):
            requests.append((url, limit, etag))
            if url == shared_records_v3.BASE + "index.json":
                return b"{}", None
            if url == shared_records_v3.BASE + "index.sig":
                return bytes(64), None
            self.fail("Rejected signature must not request shards")
        flags = {name: "0" for name in ("DEPLOOM_MCP_LOCAL_CACHE_ONLY", "DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE",
                                        "DEPLOOM_MCP_MIGRATION_OFFLINE", "DEPLOOM_MCP_KNOWLEDGE_DISABLED")}
        with tempfile.TemporaryDirectory() as work, patch.dict(os.environ, flags), observer.observe():
            root = Path(work)
            self.assertFalse(shared_records_v3.refresh(root, fetch))
            with closing(sqlite3.connect(root / shared_records_v3.DB)) as database:
                self.assertEqual(database.execute("SELECT COUNT(*) FROM edition").fetchone()[0], 0)
                self.assertEqual(database.execute("SELECT COUNT(*) FROM shard").fetchone()[0], 0)
        self.assertEqual(len(requests), 2)
        failure, = observer.receipt["verifierFailures"]
        self.assertEqual((failure["stage"], failure["schema"], failure["errorType"]), ("index", 3, "InvalidSignature"))


if __name__ == "__main__":
    unittest.main()
