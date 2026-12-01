"""Exercise the observer through the actual installed signed-reader rejection."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from deploom_mcp import public_cache, shared_records, shared_records_v2, shared_records_v3
from public_data_observations import ReadbackObservation


class InstalledObservationTests(unittest.TestCase):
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
