"""Failure, transparency and retention controls for installed public readback."""
import io
import json
import multiprocessing
import os
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import Request

import public_data_observations as observed

URL = "https://levencode-labs.github.io/deploom-npm/v3/index.json"
INDEX = {"schema": 3, "revision": 90, "recordCount": 1532, "sourceSha256": "a" * 64}


class Response(io.BytesIO):
    status = 200
    headers = {"ETag": '"public-etag"', "Age": "2", "Content-Length": "5",
               "Server": "private-server-value",
               "Authorization": "private-token", "Location": "https://other.invalid/?token=private-token",
               "Set-Cookie": "private-cookie"}

    def geturl(self):
        return "https://release-assets.githubusercontent.com/asset?token=private-token"


def modules(opening):
    transport = types.SimpleNamespace(build_opener=lambda *args: types.SimpleNamespace(open=opening),
                                      manifest_fields=lambda *args: None)
    legacy = types.SimpleNamespace(verified=lambda *args: {})
    v2 = types.SimpleNamespace(verified_index=lambda *args, **kwargs: INDEX.copy(),
                              verified_shard=lambda *args, **kwargs: [])
    return transport, legacy, v2


def abrupt_readback(output):
    """An owned test process exits without executing Python finally blocks."""
    observer = observed.ReadbackObservation(*modules(lambda *args, **kwargs: Response(b"exact")))
    def operation():
        for _ in range(16):
            with observer.public_cache.build_opener().open(Request(URL), timeout=45) as response:
                response.read(5)
        os._exit(37)
    observed.run_observed(operation, Path(output), observer)


class ReadbackObservationTests(unittest.TestCase):
    def test_existing_request_redirect_policy_timeout_body_and_verifiers_are_preserved(self):
        calls = []
        response = Response(b"exact")
        def opening(*args, **kwargs):
            calls.append((args, kwargs))
            return response
        transport, legacy, v2 = modules(opening)
        original_build = transport.build_opener
        request = Request(URL, headers={"If-None-Match": '"old"'})
        observer = observed.ReadbackObservation(transport, legacy, v2)
        with patch.object(transport, "build_opener", wraps=original_build) as builder:
            with observer.observe():
                with transport.build_opener("original-redirect-policy").open(request, timeout=45) as body:
                    self.assertEqual(body.read(7), b"exact")
                self.assertEqual(v2.verified_index(b"exact", bytes(64), schema=3), INDEX)
            builder.assert_called_once_with("original-redirect-policy")
        self.assertEqual(calls, [((request,), {"timeout": 45})])
        self.assertTrue(response.closed)
        record, = observer.receipt["requests"]
        self.assertEqual((record["route"], record["httpCode"], record["bytes"]), ("/deploom-npm/v3/index.json", 200, 5))
        self.assertEqual(record["bodySha256"], observed.sha(b"exact"))
        self.assertEqual(observer.receipt["indices"], [INDEX])
        for secret in ("private-token", "private-cookie", "public-etag", "private-server-value", "original-redirect-policy"):
            self.assertNotIn(secret, json.dumps(observer.receipt))

    def test_backend_fingerprints_and_declared_request_headers_on_200_and_304(self):
        headers = {key: "private-" + key for key in observed.HASHED_RESPONSE_HEADERS}
        headers["X-Served-By"] += "x" * 600
        for code in (200, 304):
            with self.subTest(code=code):
                calls = []
                response = Response(b"exact")
                response.headers = headers
                error = HTTPError(URL, 304, "Not Modified", headers, None)
                request = Request(URL, headers={"If-None-Match": '"private-validator"',
                                               "Accept-Encoding": "identity", "Authorization": "private-auth"})
                def opening(*args, **kwargs):
                    calls.append((args, kwargs))
                    if code == 304:
                        raise error
                    return response
                observer = observed.ReadbackObservation(*modules(opening))
                with observer.observe():
                    if code == 304:
                        with self.assertRaises(HTTPError) as caught:
                            observer.public_cache.build_opener().open(request, timeout=7)
                        self.assertIs(caught.exception, error)
                    else:
                        with observer.public_cache.build_opener().open(request, timeout=7) as body:
                            self.assertEqual(body.read(5), b"exact")
                self.assertEqual(calls, [((request,), {"timeout": 7})])
                row, = observer.receipt["requests"]
                self.assertEqual(row["httpCode"], code)
                self.assertEqual(set(row["headerFingerprints"]), {key.lower() for key in headers})
                for key, value in headers.items():
                    self.assertEqual(row["headerFingerprints"][key.lower()], {
                        "sha256": observed.sha(value[:512].encode()), "truncated": len(value) > 512})
                declared = row["declaredRequestHeaders"]
                self.assertEqual(declared["scope"], "REQUEST_OBJECT_ONLY")
                self.assertEqual(declared["ifNoneMatch"]["sha256"], observed.sha(b'"private-validator"'))
                self.assertEqual(declared["acceptEncoding"]["value"], "identity")
                self.assertNotIn("private-", json.dumps(observer.receipt))
        # http.client's automatic Accept-Encoding is not present on Request.
        self.assertNotIn("acceptEncoding", observed.declared_request_headers(Request(URL)))
        explicit = observed.declared_request_headers(Request(URL, headers={"Accept-Encoding": "private-value"}))
        self.assertEqual(explicit["acceptEncoding"]["value"], "OTHER")
        self.assertNotIn("private-value", json.dumps(explicit))

    def test_swallowed_http_error_identifies_exact_v3_route_without_retry(self):
        error = HTTPError(URL + "?secret=private-token", 404, "private-token", Response.headers, None)
        calls = []
        def opening(*args, **kwargs):
            calls.append(1)
            raise error
        transport, legacy, v2 = modules(opening)
        observer = observed.ReadbackObservation(transport, legacy, v2)
        with observer.observe():
            # The historical installed reader catches the same error and returns False.
            try:
                transport.build_opener().open(Request(URL), timeout=45)
            except HTTPError as caught:
                self.assertIs(caught, error)
                ready = False
        self.assertFalse(ready)
        self.assertEqual(len(calls), 1)
        record, = observer.receipt["requests"]
        self.assertEqual((record["route"], record["httpCode"], record["failureStage"]),
                         ("/deploom-npm/v3/index.json", 404, "open"))
        self.assertNotIn("private-token", json.dumps(observer.receipt))

    def test_timeout_type_survives_without_exception_url_or_message(self):
        error = URLError(TimeoutError("private-url?token=secret"))
        self.assertEqual(observed.error_identity(error), {"errorType": "URLError", "transportReasonType": "TimeoutError"})

    def test_not_modified_exception_still_reaches_the_installed_transport(self):
        error = HTTPError(URL, 304, "Not Modified", {"ETag": '"old"'}, None)
        def opening(*args, **kwargs):
            raise error
        transport, legacy, v2 = modules(opening)
        observer = observed.ReadbackObservation(transport, legacy, v2)
        with observer.observe():
            try:
                transport.build_opener().open(Request(URL), timeout=45)
            except HTTPError as caught:
                self.assertIs(caught, error)
                self.assertEqual(caught.code, 304)
        record, = observer.receipt["requests"]
        self.assertEqual(record["outcome"], "NOT_MODIFIED")
        self.assertEqual(record["httpCode"], 304)

    def test_read_error_and_same_exception_are_preserved(self):
        error = TimeoutError("private-url?token=secret")
        class FailingResponse(Response):
            def read(self, *args, **kwargs):
                raise error
        transport, legacy, v2 = modules(lambda *args, **kwargs: FailingResponse(b""))
        observer = observed.ReadbackObservation(transport, legacy, v2)
        with observer.observe(), self.assertRaises(TimeoutError) as caught:
            with transport.build_opener().open(Request(URL), timeout=45) as response:
                response.read(100)
        self.assertIs(caught.exception, error)
        record, = observer.receipt["requests"]
        self.assertEqual((record["errorType"], record["failureStage"]), ("TimeoutError", "read"))
        self.assertNotIn("secret", json.dumps(observer.receipt))

    def test_swallowed_verifier_failure_retains_scope_digest_and_same_error(self):
        transport, legacy, v2 = modules(lambda *args, **kwargs: None)
        error = ValueError("Knowledge shard integrity mismatch")
        def reject(*args, **kwargs):
            raise error
        v2.verified_shard = reject
        observer = observed.ReadbackObservation(transport, legacy, v2)
        with observer.observe():
            try:
                v2.verified_shard(b"tampered", {}, "ab", require_scope=True)
            except ValueError as caught:
                self.assertIs(caught, error)
        failure, = observer.receipt["verifierFailures"]
        self.assertEqual(failure, {"stage": "shard", "errorType": "ValueError", "schema": 3,
                                   "verifierReason": str(error), "bodySha256": observed.sha(b"tampered")})
        self.assertIs(v2.verified_shard, reject)

    def test_observations_are_bounded_without_dropping_requests_or_changing_results(self):
        calls = []
        def opening(*args, **kwargs):
            calls.append(1)
            response = Response(b"exact")
            response.headers = {"Date": "x" * 400 + "\r\nsecret"}
            return response
        transport, legacy, v2 = modules(opening)
        observer = observed.ReadbackObservation(transport, legacy, v2)
        with patch.object(observed, "MAX_REQUESTS", 2), observer.observe():
            for _ in range(3):
                with transport.build_opener().open(Request(URL), timeout=45) as response:
                    self.assertEqual(response.read(5), b"exact")
        self.assertEqual((len(calls), len(observer.receipt["requests"]), observer.receipt["droppedRequests"]), (3, 2, 1))
        self.assertEqual(observer.receipt["requests"][0]["headers"], {"date": "x" * 256})
        self.assertEqual(observed.route("https://private-host.invalid/project?secret=yes"), "other")

    def test_failed_or_interrupted_readback_writes_receipt_and_never_success_report(self):
        for error in (ValueError("failed gate"), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__), tempfile.TemporaryDirectory() as work:
                output = Path(work) / "readback.json"
                observer = observed.ReadbackObservation(*modules(lambda *args, **kwargs: None))
                partial = {"status": "PARTIAL", "ok": False, "sources": {"knowledgeV3": {"status": "UNKNOWN"}}}
                def operation():
                    observer.aggregate(partial)
                    raise error
                with redirect_stderr(io.StringIO()), self.assertRaises(type(error)) as caught:
                    observed.run_observed(operation, output, observer)
                self.assertIs(caught.exception, error)
                self.assertFalse(output.exists())
                receipt = json.loads(output.with_name("readback-diagnostics.json").read_bytes())
                self.assertEqual((receipt["status"], receipt["aggregateRefresh"]["status"]), ("failed", "PARTIAL"))
                self.assertEqual(receipt["aggregateRefresh"]["sources"]["knowledgeV3"], {"status": "UNKNOWN"})
                self.assertFalse(receipt["policy"]["automaticGateRetry"])

    def test_failed_index_diagnostics_preserve_original_success_and_rejection(self):
        transport, legacy, v2 = modules(lambda *args, **kwargs: None)
        observer = observed.ReadbackObservation(transport, legacy, v2)
        result = object()  # Successful future reader return lacking today's diagnostic keys.
        v2.verified_index = lambda *args, **kwargs: result
        with observer.observe():
            self.assertIs(v2.verified_index(b"x", bytes(64), schema=3), result)
        error = ValueError("original rejection")
        def rejecting(*args, **kwargs):
            raise error
        v2.verified_index = rejecting
        with patch.object(observed, "error_identity", side_effect=RuntimeError("diagnostic failure")), observer.observe():
            with self.assertRaises(ValueError) as caught:
                v2.verified_index(b"x", bytes(64), schema=3)
            self.assertIs(caught.exception, error)
        self.assertEqual(observer.receipt["observationErrors"], 2)
        class BrokenReceipt(dict):
            def __setitem__(self, name, value):
                raise RuntimeError("diagnostic receipt failure")
        observer.receipt = BrokenReceipt(observer.receipt)
        v2.verified_index = lambda *args, **kwargs: result
        with observer.observe():
            self.assertIs(v2.verified_index(b"x", bytes(64), schema=3), result)
        self.assertEqual(observer.observation_errors, 3)

    def test_failed_transport_classifiers_and_sink_cannot_change_requests_or_bytes(self):
        class BrokenSink(list):
            def append(self, value):
                raise RuntimeError("diagnostic sink failure")
        for fault in ("route", "response_identity", "declared_request_headers", "header_fingerprint", "sink", "checkpoint"):
            with self.subTest(fault=fault):
                calls = []
                def opening(*args, **kwargs):
                    calls.append((args, kwargs))
                    return Response(b"exact")
                transport, legacy, v2 = modules(opening)
                observer = observed.ReadbackObservation(transport, legacy, v2)
                if fault == "sink":
                    observer.receipt["requests"] = BrokenSink()
                    guard = patch.object(observed, "route", wraps=observed.route)
                elif fault == "checkpoint":
                    guard = patch.object(observer, "checkpoint", side_effect=OSError("diagnostic write failure"))
                else:
                    guard = patch.object(observed, fault, side_effect=RuntimeError("diagnostic failure"))
                request = Request(URL)
                with guard, observer.observe():
                    with transport.build_opener().open(request, timeout=45) as response:
                        self.assertEqual(response.read(5), b"exact")
                self.assertEqual(calls, [((request,), {"timeout": 45})])
                self.assertEqual(observer.receipt["observationErrors"], 1)

    def test_failed_http_diagnostic_classifier_preserves_same_transport_exception(self):
        for classifier in ("response_identity", "header_fingerprint", "declared_request_headers"):
            with self.subTest(classifier=classifier):
                error = HTTPError(URL, 503, "original failure", {"Server": "private-value"}, None)
                calls = []
                def opening(*args, **kwargs):
                    calls.append(1)
                    raise error
                observer = observed.ReadbackObservation(*modules(opening))
                with patch.object(observed, classifier, side_effect=RuntimeError("diagnostic failure")), observer.observe():
                    with self.assertRaises(HTTPError) as caught:
                        observer.public_cache.build_opener().open(Request(URL), timeout=45)
                self.assertIs(caught.exception, error)
                self.assertEqual(len(calls), 1)
                self.assertEqual(observer.receipt["observationErrors"], 1)

    def test_aggregate_retains_only_bounded_public_status_fields(self):
        observer = observed.ReadbackObservation(*modules(lambda *args, **kwargs: None))
        observer.aggregate({"status": "PARTIAL", "ok": False, "localPath": "/private/project",
            "sources": {"osv": {"status": "READY", "edition": "osv-1796038397-d847d5e30c66e469", "token": "secret"},
                        "knowledgeV3": {"status": "UNKNOWN", "reason": "/private/secret", "debug": "secret"},
                        "private-source": {"status": "secret"}}})
        result = observer.receipt["aggregateRefresh"]
        self.assertEqual(set(result["sources"]), {"osv", "knowledgeV1", "knowledgeV2", "knowledgeV3"})
        self.assertEqual(result["sources"]["osv"], {"status": "READY", "edition": "osv-1796038397-d847d5e30c66e469"})
        self.assertEqual(result["sources"]["knowledgeV3"], {"status": "UNKNOWN", "reason": "UNCLASSIFIED"})
        self.assertNotIn("secret", json.dumps(result))
        self.assertNotIn("private", json.dumps(result))

    def test_abrupt_exit_keeps_atomic_incomplete_checkpoint_without_success_report(self):
        with tempfile.TemporaryDirectory() as work:
            output = Path(work) / "readback.json"
            process = multiprocessing.get_context("spawn").Process(target=abrupt_readback, args=(str(output),))
            process.start()
            process.join(10)
            if process.is_alive():
                process.terminate()
                process.join(2)
                self.fail("Owned abrupt-exit control exceeded its deadline")
            self.assertEqual(process.exitcode, 37)
            self.assertFalse(output.exists())
            receipt = json.loads(output.with_name("readback-diagnostics.json").read_bytes())
            self.assertEqual(receipt["status"], "running")
            self.assertNotIn("completedAt", receipt)
            self.assertEqual(len(receipt["requests"]), 16)
            self.assertTrue(all(row["bodySha256"] == observed.sha(b"exact") for row in receipt["requests"]))
            self.assertFalse(list(Path(work).glob("*.tmp")))

    def test_final_receipt_failure_preserves_original_failure_and_cannot_create_success(self):
        for original in (ValueError("original gate failure"), None):
            with self.subTest(original=original), tempfile.TemporaryDirectory() as work:
                output = Path(work) / "readback.json"
                observer = observed.ReadbackObservation(*modules(lambda *args, **kwargs: None))
                checkpoint = observer.checkpoint
                attempts, calls = [], []
                sink_error = OSError("diagnostic disk failure")
                def failing_checkpoint(*args, **kwargs):
                    attempts.append(1)
                    if len(attempts) == 1:
                        return checkpoint(*args, **kwargs)
                    raise sink_error
                def operation():
                    calls.append(1)
                    if original is not None:
                        raise original
                    return {"status": "READY"}
                expected = original if original is not None else sink_error
                with patch.object(observer, "checkpoint", failing_checkpoint), redirect_stderr(io.StringIO()):
                    with self.assertRaises(type(expected)) as caught:
                        observed.run_observed(operation, output, observer)
                self.assertIs(caught.exception, expected)
                self.assertEqual(len(calls), 1)
                self.assertFalse(output.exists())
                retained = json.loads(output.with_name("readback-diagnostics.json").read_bytes())
                self.assertEqual(retained["status"], "running")
                self.assertNotIn("completedAt", retained)

    def test_success_and_preexisting_attempts_remain_distinct(self):
        with tempfile.TemporaryDirectory() as work:
            output = Path(work) / "readback.json"
            observer = observed.ReadbackObservation(*modules(lambda *args, **kwargs: None))
            result = {"aggregateRefresh": {"status": "READY", "ok": True}}
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(observed.run_observed(lambda: result, output, observer), result)
            self.assertEqual(json.loads(output.read_bytes()), result)
            diagnostics = output.with_name("readback-diagnostics.json")
            original = diagnostics.read_bytes()
            with self.assertRaisesRegex(ValueError, "outputs must be new"):
                observed.run_observed(lambda: self.fail("must not execute again"), output, observer)
            self.assertEqual(diagnostics.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
