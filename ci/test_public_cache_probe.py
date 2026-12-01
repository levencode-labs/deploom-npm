"""Controls for public cache diagnostics; no network or installed MCP needed."""
import importlib.util
import io
import json
import sys
import tempfile
import time
import types
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError


def load_probe():
    package = types.ModuleType("deploom_mcp")
    transport = types.ModuleType("deploom_mcp.public_cache")
    records = types.ModuleType("deploom_mcp.shared_records")
    transport.POINTER = "https://levencode-labs.github.io/deploom-npm/v1/osv.json"
    transport.RELEASES = "https://github.com/levencode-labs/deploom-npm/releases/download/"
    transport.get = transport.refresh = lambda *args: None
    transport.build_opener = lambda *args: None
    records.BASE = "https://levencode-labs.github.io/deploom-npm/v1/"
    package.public_cache, package.shared_records = transport, records
    spec = importlib.util.spec_from_file_location("deploom_public_cache_probe_test", Path(__file__).with_name("probe_public_cache.py"))
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"deploom_mcp": package, "deploom_mcp.public_cache": transport,
                                  "deploom_mcp.shared_records": records}):
        spec.loader.exec_module(module)
    return module


probe = load_probe()


class CacheProbeDiagnosticTests(unittest.TestCase):
    def test_transport_observation_preserves_response_requests_and_safe_headers(self):
        response = types.SimpleNamespace(status=200, headers={"ETag": '"test-etag"', "Age": "2", "X-Cache": "HIT",
            "Location": "https://release-assets.githubusercontent.com/file?jwt=private-token",
            "Set-Cookie": "private-cookie", "Authorization": "private-token"},
            geturl=lambda: "https://release-assets.githubusercontent.com/file?jwt=private-token")
        calls = []
        opener = types.SimpleNamespace(open=lambda *args, **kwargs: calls.append((args, kwargs)) or response)

        def get(url, limit, etag):
            actual = probe.public_cache.build_opener("original-redirect-policy").open(url, timeout=7)
            self.assertIs(actual, response)
            self.assertEqual((limit, etag), (32, '"old"'))
            return b"exact-body", '"test-etag"'

        observations = []
        with patch.object(probe.public_cache, "build_opener", return_value=opener) as factory, patch.object(probe, "get", get):
            result = probe.observed_get("https://github.com/public", 32, '"old"', observations)
            factory.assert_called_once_with("original-redirect-policy")
        self.assertEqual(result, (b"exact-body", '"test-etag"'))
        self.assertEqual(calls, [(("https://github.com/public",), {"timeout": 7})])
        self.assertEqual(observations[0]["headers"], {"age": "2", "x-cache": "HIT"})
        self.assertEqual(observations[0]["httpCode"], 200)
        self.assertEqual(observations[0]["finalHost"], "release-assets.githubusercontent.com")
        encoded = json.dumps(observations)
        for secret in ("private-token", "private-cookie", "test-etag", "Location", "Set-Cookie"):
            self.assertNotIn(secret, encoded)

    def test_http_failure_is_observed_and_same_exception_is_preserved(self):
        error = HTTPError("https://github.com/public?private=value", 304, "Not Modified", {"ETag": '"old"'}, None)
        def opening(*args, **kwargs):
            raise error
        def get(*args):
            return probe.public_cache.build_opener().open("public")
        observations = []
        with patch.object(probe.public_cache, "build_opener", return_value=types.SimpleNamespace(open=opening)), \
             patch.object(probe, "get", get), self.assertRaises(HTTPError) as caught:
            probe.observed_get("public", 10, '"old"', observations)
        self.assertIs(caught.exception, error)
        self.assertEqual(observations[0]["httpCode"], 304)
        self.assertNotIn("private", json.dumps(observations))

    def test_identical_body_with_changed_etag_is_classified_without_a_cause_claim(self):
        cold = [{"route": "records-index", "outcome": "BODY", "bytes": 5, "bodySha256": "a" * 64,
                 "returnedEtagSha256Prefix": "old"}]
        warm = [{**cold[0], "returnedEtagSha256Prefix": "new"}]
        self.assertEqual(probe.classify_warm(cold, warm), [{"route": "records-index",
            "observation": "UNCHANGED_BYTES_NEW_ETAG", "cause": "UNCLASSIFIED"}])
        warm[0]["bodySha256"] = "b" * 64
        self.assertEqual(probe.classify_warm(cold, warm)[0]["observation"], "CHANGED_BYTES")

    def exercise_warm(self, return_body):
        phases = {"osv": 0, "records": 0}
        def get(url, limit, etag, observations):
            if etag and (url == probe.POINTER or not return_body):
                return None, etag
            return b"same-data", '"new"' if etag else '"old"'
        def refresh_osv(root, fetch):
            fetch(probe.POINTER, 4096, '"old"' if phases["osv"] else None)
            phases["osv"] += 1
            return "public-osv-tag"
        def refresh_records(root, fetch):
            fetch(probe.shared_records.BASE + "cache.json", 4096, '"old"' if phases["records"] else None)
            phases["records"] += 1
            return True
        lookup = {"status": "found", "authority": "ADVISORY_ONLY", "snapshotSource": "verified-pages"}
        receipt = {}
        with tempfile.TemporaryDirectory() as work, patch.object(probe, "observed_get", get), \
             patch.object(probe, "refresh", refresh_osv), \
             patch.object(probe.shared_records, "refresh", refresh_records, create=True), \
             patch.object(probe.shared_records, "lookup", return_value=lookup, create=True), redirect_stderr(io.StringIO()):
            if return_body:
                with self.assertRaisesRegex(ValueError, "Strict warm-cache gate failed"):
                    probe.probe(Path(work) / "one", receipt)
            else:
                result = probe.probe(Path(work) / "one", receipt)
                self.assertEqual([row[2] for row in result[2]], [0, 0])
        return receipt

    def test_unchanged_bytes_cannot_relax_empty_304_acceptance(self):
        receipt = self.exercise_warm(True)
        self.assertEqual(receipt["profiles"][0]["status"], "failed")
        self.assertEqual(receipt["profiles"][0]["comparisons"][0]["observation"], "UNCHANGED_BYTES_NEW_ETAG")
        self.assertEqual(len(receipt["profiles"][0]["cold"]), 2)
        self.assertEqual(len(receipt["profiles"][0]["warm"]), 2)

    def test_exact_empty_304_pair_still_passes(self):
        receipt = self.exercise_warm(False)
        self.assertEqual(receipt["profiles"][0]["status"], "passed")
        self.assertEqual(receipt["profiles"][0]["comparisons"], [])

    def test_header_values_are_bounded_and_unknown_redirect_hosts_are_not_exposed(self):
        response = types.SimpleNamespace(status=200, headers={"Date": "x" * 300 + "\r\nprivate", "X-Unknown": "private"},
                                         geturl=lambda: "https://private-host.invalid/signed?secret=x")
        result = probe.response_metadata(response, time.monotonic())
        self.assertEqual(result["headers"]["date"], "x" * 256)
        self.assertEqual(result["finalHost"], "other")
        self.assertNotIn("private", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
