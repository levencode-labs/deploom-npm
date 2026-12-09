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
from urllib.request import Request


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
    def test_backend_fingerprints_and_declared_headers_preserve_success_and_304(self):
        url = probe.POINTER
        headers = {key: "private-" + key for key in probe.HASHED_RESPONSE_HEADERS}
        headers["Via"] += "x" * 600
        for code in (200, 304):
            with self.subTest(code=code):
                response = io.BytesIO(b"exact")
                response.headers, response.status, response.geturl = headers, 200, lambda: url
                error = HTTPError(url, 304, "Not Modified", headers, None)
                request = Request(url, headers={"If-None-Match": '"private-validator"', "Accept-Encoding": "identity"})
                calls = []
                def opening(*args, **kwargs):
                    calls.append((args, kwargs))
                    if code == 304:
                        raise error
                    return response
                def get(*args):
                    with probe.public_cache.build_opener().open(request, timeout=7) as body:
                        return body.read(5), '"original-tag"'
                observations = []
                with patch.object(probe.public_cache, "build_opener", return_value=types.SimpleNamespace(open=opening)), \
                     patch.object(probe, "get", get):
                    if code == 304:
                        with self.assertRaises(HTTPError) as caught:
                            probe.observed_get(url, 5, '"private-validator"', observations)
                        self.assertIs(caught.exception, error)
                    else:
                        self.assertEqual(probe.observed_get(url, 5, '"private-validator"', observations),
                                         (b"exact", '"original-tag"'))
                self.assertEqual(calls, [((request,), {"timeout": 7})])
                row, = observations
                self.assertEqual(row["httpCode"], code)
                self.assertEqual(set(row["headerFingerprints"]), {key.lower() for key in headers})
                for key, value in headers.items():
                    self.assertEqual(row["headerFingerprints"][key.lower()], {
                        "sha256": probe.hashlib.sha256(value[:512].encode()).hexdigest(), "truncated": len(value) > 512})
                self.assertEqual(row["declaredRequestHeaders"]["scope"], "REQUEST_OBJECT_ONLY")
                self.assertEqual(row["declaredRequestHeaders"]["ifNoneMatch"]["sha256"],
                                 probe.hashlib.sha256(b'"private-validator"').hexdigest())
                self.assertEqual(row["declaredRequestHeaders"]["acceptEncoding"]["value"], "identity")
                self.assertNotIn("private-", json.dumps(observations))
        self.assertNotIn("acceptEncoding", probe.declared_request_headers(Request(url)))
        explicit = probe.declared_request_headers(Request(url, headers={"Accept-Encoding": "private-value"}))
        self.assertEqual(explicit["acceptEncoding"]["value"], "OTHER")
        self.assertNotIn("private-value", json.dumps(explicit))

    def test_classifier_or_sink_failure_preserves_original_response_and_exception(self):
        class BrokenSink(list):
            def append(self, value):
                raise RuntimeError("diagnostic sink failure")
        for fault in ("response_metadata", "declared_request_headers", "header_fingerprint", "sink"):
            for failed in (False, True):
                with self.subTest(fault=fault, failed=failed):
                    calls = []
                    headers = {"Server": "private-value"}
                    response = io.BytesIO(b"exact")
                    response.headers, response.status, response.geturl = headers, 200, lambda: probe.POINTER
                    error = HTTPError(probe.POINTER, 304, "Not Modified", headers, None)
                    request = Request(probe.POINTER)
                    def opening(*args, **kwargs):
                        calls.append((args, kwargs))
                        if failed:
                            raise error
                        return response
                    def get(*args):
                        with probe.public_cache.build_opener().open(request, timeout=7) as body:
                            return body.read(5), '"original-tag"'
                    observations = BrokenSink() if fault == "sink" else []
                    guard = (patch.object(probe, "response_metadata", wraps=probe.response_metadata) if fault == "sink"
                             else patch.object(probe, fault, side_effect=RuntimeError("diagnostic failure")))
                    with guard, patch.object(probe, "get", get), \
                         patch.object(probe.public_cache, "build_opener", return_value=types.SimpleNamespace(open=opening)):
                        if failed:
                            with self.assertRaises(HTTPError) as caught:
                                probe.observed_get(probe.POINTER, 5, None, observations)
                            self.assertIs(caught.exception, error)
                        else:
                            self.assertEqual(probe.observed_get(probe.POINTER, 5, None, observations),
                                             (b"exact", '"original-tag"'))
                    self.assertEqual(calls, [((request,), {"timeout": 7})])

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
        resource = probe.hashlib.sha256((probe.shared_records.BASE + "cache.json").encode()).hexdigest()
        cold = [{"route": "records-index", "requestUrlSha256": resource,
                 "outcome": "BODY", "bytes": 5, "bodySha256": "a" * 64,
                 "returnedEtagSha256Prefix": "old"}]
        warm = [{**cold[0], "returnedEtagSha256Prefix": "new"}]
        self.assertEqual(probe.classify_warm(cold, warm), [{"route": "records-index",
            "requestUrlSha256": resource, "observation": "UNCHANGED_BYTES_NEW_ETAG", "cause": "UNCLASSIFIED"}])
        warm[0]["bodySha256"] = "b" * 64
        self.assertEqual(probe.classify_warm(cold, warm)[0]["observation"], "CHANGED_BYTES")

    def test_release_manifest_is_not_compared_with_the_blob(self):
        manifest_url = probe.RELEASES + "example/manifest.json"
        blob_url = probe.RELEASES + "example/npm.sqlite.gz"
        manifest = {"route": "osv-release", "requestUrlSha256": probe.hashlib.sha256(manifest_url.encode()).hexdigest(),
                    "outcome": "BODY", "bytes": 424, "bodySha256": "a" * 64,
                    "returnedEtagSha256Prefix": "manifest-tag"}
        blob = {**manifest, "requestUrlSha256": probe.hashlib.sha256(blob_url.encode()).hexdigest(),
                "bytes": 7416814, "bodySha256": "b" * 64, "returnedEtagSha256Prefix": "blob-tag"}
        comparison, = probe.classify_warm([manifest, blob], [manifest.copy()])
        self.assertEqual(comparison["observation"], "UNCHANGED_BYTES_FULL_RESPONSE")
        self.assertEqual(comparison["route"], "osv-release")
        self.assertEqual(comparison["requestUrlSha256"], manifest["requestUrlSha256"])
        self.assertEqual(comparison["cause"], "UNCLASSIFIED")

        changed = {**manifest, "bodySha256": "c" * 64}
        self.assertEqual(probe.classify_warm([manifest, blob], [changed])[0]["observation"], "CHANGED_BYTES")

    def test_missing_resource_identity_cannot_fall_back_to_the_route(self):
        row = {"route": "osv-release", "outcome": "BODY", "bytes": 424,
               "bodySha256": "a" * 64, "returnedEtagSha256Prefix": "same"}
        for value in (None, "", "not-a-url-fingerprint"):
            candidate = {**row, "requestUrlSha256": value}
            with self.subTest(value=value):
                comparison, = probe.classify_warm([candidate], [candidate.copy()])
                self.assertEqual(comparison["observation"], "NO_COMPARABLE_COLD_BODY")
                self.assertEqual(comparison["cause"], "UNCLASSIFIED")

    def test_another_resource_under_the_same_route_has_no_comparable_body(self):
        cold = {"route": "osv-release", "outcome": "BODY", "bytes": 5, "bodySha256": "a" * 64,
                "requestUrlSha256": "b" * 64, "returnedEtagSha256Prefix": "same"}
        warm = {**cold, "requestUrlSha256": "c" * 64}
        self.assertEqual(probe.classify_warm([cold], [warm])[0]["observation"], "NO_COMPARABLE_COLD_BODY")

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

    def test_resource_fingerprint_is_for_the_input_url_without_exposing_it(self):
        url = probe.POINTER + "?private=private-token"
        with patch.object(probe, "POINTER", url):
            receipt = self.exercise_warm(False)
        expected = probe.hashlib.sha256(url.encode()).hexdigest()
        for stage in ("cold", "warm"):
            self.assertEqual(receipt["profiles"][0][stage][0]["requestUrlSha256"], expected)
        encoded = json.dumps(receipt)
        self.assertNotIn(url, encoded)
        self.assertNotIn("private-token", encoded)

    def test_header_values_are_bounded_and_unknown_redirect_hosts_are_not_exposed(self):
        response = types.SimpleNamespace(status=200, headers={"Date": "x" * 300 + "\r\nprivate", "X-Unknown": "private"},
                                         geturl=lambda: "https://private-host.invalid/signed?secret=x")
        result = probe.response_metadata(response, time.monotonic())
        self.assertEqual(result["headers"]["date"], "x" * 256)
        self.assertEqual(result["finalHost"], "other")
        self.assertNotIn("private", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
