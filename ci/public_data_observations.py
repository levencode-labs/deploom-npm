"""Bounded observations of the unchanged installed public-data readback.

Older published readers intentionally return False after a transport or verifier
error. Observe their existing calls so that a failed gate retains its cause,
without introducing a second fetch, retry, fallback or alternative verifier.
"""
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request

MAX_REQUESTS = 4112  # Two maximum-size sharded editions, plus their fixed files.
MAX_FAILURES = 32
HEADER_HASH_LIMIT = 512
HASHED_RESPONSE_HEADERS = ("X-Served-By", "Via", "Server", "X-GitHub-Request-Id")
PUBLIC_HOSTS = {"levencode-labs.github.io", "github.com", "release-assets.githubusercontent.com"}
PUBLIC_PATH = re.compile(r"/deploom-npm/v[123]/(?:index\.(?:json|sig)|freshness\.(?:json|sig)|"
                         r"cache\.(?:json|sig)|osv\.json|shards/[a-f0-9]{2}/[a-f0-9]{64}\.json)\Z")
SAFE_REASONS = {
    "Invalid v2 signed index size", "Invalid signed index structure", "Invalid knowledge bucket",
    "Invalid shard descriptor", "Invalid shard filename, bytes or count", "Knowledge edition exceeds limits",
    "Knowledge record-count mismatch", "Knowledge shard integrity mismatch", "Invalid knowledge shard schema",
    "Scoped knowledge requires explicit evidence scope", "Record belongs to another bucket",
    "Duplicate knowledge IDs within shard", "Installed aggregate public-cache refresh is not READY",
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def header_fingerprint(value):
    if not isinstance(value, str):
        return None
    return {"sha256": sha(value[:HEADER_HASH_LIMIT].encode("utf-8", errors="replace")),
            "truncated": len(value) > HEADER_HASH_LIMIT}


def declared_request_headers(request):
    """Only headers present on Request; this is not a wire-level observation."""
    if not isinstance(request, Request):
        return {"scope": "NOT_OBSERVED"}
    result = {"scope": "REQUEST_OBJECT_ONLY"}
    etag = request.get_header("If-none-match")
    if isinstance(etag, str):
        result["ifNoneMatch"] = header_fingerprint(etag)
    encoding = request.get_header("Accept-encoding")
    if isinstance(encoding, str):
        result["acceptEncoding"] = {**header_fingerprint(encoding),
            "value": encoding if encoding in {"identity", "gzip", "deflate", "br"} else "OTHER"}
    return result


def error_identity(error):
    result = {"errorType": type(error).__name__}
    message = str(error)
    if message in SAFE_REASONS:
        result["verifierReason"] = message
    # Never retain arbitrary exception text: it can include a signed URL.
    if isinstance(error, HTTPError):
        result["httpCode"] = error.code
    elif isinstance(error, URLError) and isinstance(error.reason, BaseException):
        result["transportReasonType"] = type(error.reason).__name__
    return result


def route(url):
    parsed = urlsplit(url)
    if parsed.hostname == "levencode-labs.github.io" and PUBLIC_PATH.fullmatch(parsed.path):
        return parsed.path
    if parsed.hostname == "github.com" and parsed.path.startswith("/levencode-labs/deploom-npm/releases/download/osv-"):
        return "osv-release-manifest" if parsed.path.endswith("/manifest.json") else "osv-release-database"
    return "other"


def response_identity(response):
    headers = response.headers or {}
    selected = {}
    for key in ("Date", "Last-Modified", "Age", "Cache-Control", "Expires", "Content-Length",
                "Vary", "Content-Encoding", "X-Cache", "X-Cache-Hits"):
        value = headers.get(key)
        if isinstance(value, str):
            selected[key.lower()] = "".join(char for char in value[:256] if 32 <= ord(char) <= 126)
    etag = headers.get("ETag")
    host = urlsplit(response.geturl()).hostname
    fingerprints = {key.lower(): header_fingerprint(headers.get(key)) for key in HASHED_RESPONSE_HEADERS
                    if isinstance(headers.get(key), str)}
    return {"httpCode": getattr(response, "status", getattr(response, "code", None)),
            "finalHost": host if host in PUBLIC_HOSTS else "other", "headers": selected,
            "headerFingerprints": fingerprints,
            "etagSha256": sha(etag.encode("utf-8", errors="replace")) if isinstance(etag, str) else None}


class ObservedResponse:
    def __init__(self, response, record, observer):
        self.response, self.record, self.observer = response, record, observer
        self.digest, self.size = hashlib.sha256(), 0

    def __getattr__(self, name):
        return getattr(self.response, name)

    def __enter__(self):
        self.response.__enter__()
        return self

    def __exit__(self, *args):
        return self.response.__exit__(*args)

    def read(self, *args, **kwargs):
        try:
            raw = self.response.read(*args, **kwargs)
        except BaseException as error:
            if self.record is not None:
                self.observer.note(lambda: self.record.update(outcome="ERROR", failureStage="read", **error_identity(error)))
                self.observer.note(lambda: self.observer.checkpoint(force=True))
            raise
        def retain():
            self.digest.update(raw)
            self.size += len(raw)
            if self.record is not None:
                self.record.update(outcome="BODY", bytes=self.size, bodySha256=self.digest.hexdigest())
        self.observer.note(retain)
        self.observer.note(self.observer.checkpoint)
        return raw


class ReadbackObservation:
    def __init__(self, public_cache, legacy, v2):
        self.public_cache, self.legacy, self.v2 = public_cache, legacy, v2
        self.observation_errors = 0
        self.diagnostics_path, self.checkpoint_requests = None, 0
        self.receipt = {"schema": 1, "status": "running", "startedAt": now(),
                        "policy": {"automaticGateRetry": False, "acceptanceUnchanged": True},
                        "requests": [], "verifierFailures": [], "indices": [],
                        "droppedRequests": 0, "droppedFailures": 0, "observationErrors": 0,
                        "python": sys.version.split()[0], "runtimeModules": {}}
        for name, module in (("publicCache", public_cache), ("legacy", legacy), ("v2", v2)):
            filename = getattr(module, "__file__", None)
            if filename:
                self.note(lambda: self.receipt["runtimeModules"].update({name: {"sha256": sha(Path(filename).read_bytes())}}))
        for key in ("GITHUB_SHA", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"):
            value = os.environ.get(key, "")
            if re.fullmatch(r"[a-f0-9]{1,64}", value):
                self.receipt[key] = value

    def note(self, operation, default=None):
        """An observation failure cannot replace a production result or exception."""
        try:
            return operation()
        except Exception:
            self.observation_errors += 1
            try:
                self.receipt["observationErrors"] = self.observation_errors
            except Exception:
                pass  # A broken diagnostic sink must not mask the production operation.
            return default

    def checkpoint(self, *, force=False):
        if self.diagnostics_path is None:
            return
        count = len(self.receipt["requests"])
        if not force and count - self.checkpoint_requests < 16:
            return
        # A terminated process leaves either the preceding complete receipt or
        # the new complete receipt, never a partially rewritten JSON file.
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.diagnostics_path.parent,
                                             prefix=self.diagnostics_path.name + ".", suffix=".tmp", delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(self.receipt, stream, sort_keys=True, indent=2)
                stream.write("\n")
            os.replace(temporary, self.diagnostics_path)
            self.checkpoint_requests = count
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def aggregate(self, health):
        def retain():
            # Do not copy future reader fields, filesystem paths or arbitrary text.
            status = health.get("status")
            value = {"status": status if status in {"READY", "PARTIAL", "FAILED"} else "UNRECOGNIZED",
                     "ok": health.get("ok") is True, "sources": {}}
            reasons = {"KNOWLEDGE_REFRESH_FAILED", "SNAPSHOT_STALE", "SNAPSHOT_UNAVAILABLE", "REFRESH_DISABLED_BY_POLICY"}
            for name in ("osv", "knowledgeV1", "knowledgeV2", "knowledgeV3"):
                source = health.get("sources", {}).get(name, {})
                status = source.get("status")
                row = {"status": status if status in {"READY", "UNKNOWN"} else "UNRECOGNIZED"}
                if "reason" in source:
                    row["reason"] = source["reason"] if source["reason"] in reasons else "UNCLASSIFIED"
                edition = source.get("edition")
                if name == "osv" and isinstance(edition, str) and re.fullmatch(r"osv-[0-9]{1,12}-[a-f0-9]{16}", edition):
                    row["edition"] = edition
                value["sources"][name] = row
            self.receipt["aggregateRefresh"] = value
        self.note(retain)
        self.note(lambda: self.checkpoint(force=True))

    def verifier_failure(self, name, args, kwargs, error):
        if len(self.receipt["verifierFailures"]) < MAX_FAILURES:
            record = {"stage": name, **error_identity(error)}
            if name == "index":
                schema = kwargs.get("schema", 2)
                record["schema"] = schema if type(schema) is int and schema in (2, 3) else None
            elif name == "shard":
                record["schema"] = 3 if kwargs.get("require_scope") else 2
            if args and isinstance(args[0], bytes):
                record["bodySha256"] = sha(args[0])
            self.receipt["verifierFailures"].append(record)
        else:
            self.receipt["droppedFailures"] += 1

    def index_identity(self, result):
        if len(self.receipt["indices"]) >= 16:
            return
        value = {key: result[key] for key in ("schema", "revision", "recordCount", "sourceSha256")}
        if (value["schema"] not in (2, 3) or type(value["revision"]) is not int
                or not 25 <= value["revision"] < 2**53 or type(value["recordCount"]) is not int
                or not 1 <= value["recordCount"] <= 50_000 or not isinstance(value["sourceSha256"], str)
                or not re.fullmatch(r"[a-f0-9]{64}", value["sourceSha256"])):
            return
        self.receipt["indices"].append(value)

    def verifier(self, name, original):
        def verify(*args, **kwargs):
            try:
                result = original(*args, **kwargs)
            except BaseException as error:
                self.note(lambda: self.verifier_failure(name, args, kwargs, error))
                self.note(lambda: self.checkpoint(force=True))
                raise
            if name == "index":
                self.note(lambda: self.index_identity(result))
            return result
        return verify

    @contextmanager
    def observe(self):
        original_build = self.public_cache.build_opener
        recorder = self

        def build(*args, **kwargs):
            opener = original_build(*args, **kwargs)

            class Opener:
                def open(self, request, *args, **kwargs):
                    def begin():
                        if len(recorder.receipt["requests"]) < MAX_REQUESTS:
                            row = {"route": route(getattr(request, "full_url", request)), "startedAt": now()}
                            recorder.receipt["requests"].append(row)
                            return row
                        recorder.receipt["droppedRequests"] += 1
                    record = recorder.note(begin)
                    if record is not None:
                        recorder.note(lambda: record.update(declaredRequestHeaders=declared_request_headers(request)))
                    started = recorder.note(time.monotonic)
                    try:
                        response = opener.open(request, *args, **kwargs)
                    except BaseException as error:
                        def retain_failure():
                            record.update(outcome="ERROR", failureStage="open", **error_identity(error))
                            if isinstance(error, HTTPError):
                                record.update(response_identity(error))
                                if error.code == 304:
                                    record["outcome"] = "NOT_MODIFIED"
                        if record is not None:
                            recorder.note(retain_failure)
                            recorder.note(lambda: recorder.checkpoint(force=True))
                        raise
                    finally:
                        if record is not None and started is not None:
                            recorder.note(lambda: record.update(headersReceivedAfterMs=round((time.monotonic() - started) * 1000, 3)))
                    if record is not None:
                        recorder.note(lambda: record.update(response_identity(response)))
                    return ObservedResponse(response, record, recorder)

            return Opener()

        with ExitStack() as stack:
            stack.enter_context(patch.object(self.public_cache, "build_opener", build))
            for module, attribute, name in ((self.v2, "verified_index", "index"),
                                             (self.v2, "verified_shard", "shard"),
                                             (self.legacy, "verified", "legacy"),
                                             (self.public_cache, "manifest_fields", "osv-manifest")):
                stack.enter_context(patch.object(module, attribute, self.verifier(name, getattr(module, attribute))))
            yield


def run_observed(operation, output, observation):
    """Keep the success report separate from a receipt written on every outcome."""
    output = Path(output)
    diagnostics = output.with_name(output.stem + "-diagnostics.json")
    if output.exists() or diagnostics.exists():
        raise ValueError("Readback outputs must be new; retain the preceding attempt")
    observation.diagnostics_path = diagnostics
    observation.checkpoint(force=True)
    try:
        with observation.observe():
            result = operation()
        report = json.dumps(result, sort_keys=True, indent=2) + "\n"
        observation.receipt["status"] = "passed"
        observation.receipt["completedAt"] = now()
        # A diagnostic write failure after successful verification fails the
        # gate before a successful acceptance file can be created.
        observation.checkpoint(force=True)
        output.write_text(report, encoding="utf-8")
    except BaseException as error:
        observation.note(lambda: observation.receipt.update(status="failed", completedAt=now()))
        observation.note(lambda: observation.receipt.update(error_identity(error)))
        try:
            observation.checkpoint(force=True)
        except BaseException:
            # Retain the original gate/operation exception, including an
            # interruption. The preceding atomic checkpoint stays incomplete.
            try:
                print("Diagnostic final write failed; original readback failure preserved.", file=sys.stderr, flush=True)
            except BaseException:
                pass
        raise
    print(report, end="")
    print(json.dumps({"readbackStatus": "passed", "diagnostics": diagnostics.name}), file=sys.stderr, flush=True)
    return result
