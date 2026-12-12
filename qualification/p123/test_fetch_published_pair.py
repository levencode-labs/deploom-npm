"""The replay must only execute the archives whose public bytes were verified."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fetch_published_pair as pair
from read_components import Mismatch


class PublishedPairTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.out = Path(root.name)
        self.file = self.out / "test.json"
        self.report = json.loads(pair.FIRST.read_bytes())
        self.target = "linux-x64"
        self.entry = self.report["archives"][self.target]
        self.data = b"fixture"
        self.entry.update(bytes=len(self.data), sha256=hashlib.sha256(self.data).hexdigest(),
                          integrity="sha512-" + base64.b64encode(hashlib.sha512(self.data).digest()).decode())

    def fetch(self):
        self.file.write_text(json.dumps(self.report))
        return pair.archive(self.file, "0.2.31", pair.PREVIOUS, self.target, self.out)

    def test_no_download_before_identifying_the_release(self):
        for record, key, value in [(self.report, "commit", pair.COMMIT),
                                   (self.report, "provenanceVerified", False),
                                   (self.report, "hostImmutable", False),
                                   (self.entry, "name", "../wrong.tgz"),
                                   (self.entry, "bytes", 0),
                                   (self.report, "archives", {self.target: self.entry})]:
            with self.subTest(field=key), patch.dict(record, {key: value}), patch.object(pair, "get") as get:
                with self.assertRaises(Mismatch):
                    self.fetch()
                get.assert_not_called()

    def test_both_digests_and_size_are_enforced(self):
        with patch.object(pair, "get", return_value=self.data):
            self.assertEqual(self.fetch().read_bytes(), self.data)
            for key, value in [("sha256", "0" * 64), ("integrity", "sha512-invalid"), ("bytes", 2)]:
                with self.subTest(field=key), patch.dict(self.entry, {key: value}):
                    with self.assertRaises((Mismatch, ValueError)):
                        self.fetch()


if __name__ == "__main__":
    unittest.main()
