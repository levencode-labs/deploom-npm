"""Read deployed public data twice on independent packaged clients and count bytes."""
import argparse
import asyncio
import hashlib
import json
import os
import importlib.metadata
import re
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

from deploom_mcp.public_cache import POINTER, RELEASES, get, refresh
from deploom_mcp import shared_records, public_cache

HEADER_HASH_LIMIT = 512
HASHED_RESPONSE_HEADERS = ("X-Served-By", "Via", "Server", "X-GitHub-Request-Id")


def header_fingerprint(value):
    if not isinstance(value, str):
        return None
    return {"sha256": hashlib.sha256(value[:HEADER_HASH_LIMIT].encode("utf-8", errors="replace")).hexdigest(),
            "truncated": len(value) > HEADER_HASH_LIMIT}


def declared_request_headers(request):
    """Do not infer http.client's automatic wire headers from a Request object."""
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


def etag_digest(value):
    if not isinstance(value, str) or not value:
        return None
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()[:16]


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def response_metadata(response, started):
    """Retain public cache headers, never signed URLs or arbitrary header values."""
    headers = response.headers or {}
    selected = {}
    for key in ("Date", "Last-Modified", "Age", "Cache-Control", "Expires", "Content-Length",
                "Vary", "Content-Encoding", "X-Cache", "X-Cache-Hits"):
        value = headers.get(key)
        if isinstance(value, str):
            selected[key.lower()] = "".join(char for char in value[:256] if 32 <= ord(char) <= 126)
    host = urlsplit(response.geturl()).hostname
    known_hosts = {"levencode-labs.github.io", "github.com", "release-assets.githubusercontent.com"}
    fingerprints = {key.lower(): header_fingerprint(headers.get(key)) for key in HASHED_RESPONSE_HEADERS
                    if isinstance(headers.get(key), str)}
    return {"httpCode": getattr(response, "status", getattr(response, "code", None)),
            "headersReceivedAfterMs": round((time.monotonic() - started) * 1000, 3),
            "finalHost": host if host in known_hosts else "other",
            "headerFingerprints": fingerprints,
            "etagSha256Prefix": etag_digest(headers.get("ETag")), "headers": selected}


def observed_get(url, limit, etag, observations):
    """Observe the installed get() transport without changing retries or requests."""
    original_build = public_cache.build_opener

    def build(*handlers):
        opener = original_build(*handlers)

        class Observer:
            def open(self, *args, **kwargs):
                try:
                    started = time.monotonic()
                except Exception:
                    started = None
                request = args[0] if args else kwargs.get("fullurl")
                def retain(response):
                    # A diagnostic classifier/sink may not change get()'s
                    # original response, exception, body, or request count.
                    try:
                        if len(observations) < 4:
                            row = response_metadata(response, started)
                            row["declaredRequestHeaders"] = declared_request_headers(request)
                            observations.append(row)
                    except Exception:
                        pass
                try:
                    response = opener.open(*args, **kwargs)
                except HTTPError as error:
                    retain(error)
                    raise
                retain(response)
                return response

        return Observer()

    with patch.object(public_cache, "build_opener", build):
        return get(url, limit, etag)


def classify_warm(cold, warm):
    """Describe observed byte/validator relationships; do not guess a CDN cause."""
    def resource_identity(row):
        value = row.get("requestUrlSha256")
        return value if isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) else None

    before = {identity: row for row in cold if row.get("outcome") == "BODY"
              and (identity := resource_identity(row)) is not None}
    comparisons = []
    for row in warm:
        if row.get("outcome") != "BODY":
            continue
        identity = resource_identity(row)
        previous = before.get(identity)
        if previous is None:
            observation = "NO_COMPARABLE_COLD_BODY"
        elif (row.get("bodySha256"), row.get("bytes")) != (previous.get("bodySha256"), previous.get("bytes")):
            observation = "CHANGED_BYTES"
        elif row.get("returnedEtagSha256Prefix") != previous.get("returnedEtagSha256Prefix"):
            observation = "UNCHANGED_BYTES_NEW_ETAG"
        else:
            observation = "UNCHANGED_BYTES_FULL_RESPONSE"
        comparisons.append({"route": row["route"], "requestUrlSha256": identity,
                            "observation": observation, "cause": "UNCLASSIFIED"})
    return comparisons


def probe(directory, receipt=None):
    requests = []
    trace = {"profile": directory.name if directory.name in {"one", "two"} else "other",
             "startedAt": utc_now(), "status": "running", "stage": "cold", "cold": [], "warm": []}
    if receipt is not None:
        receipt.setdefault("profiles", []).append(trace)
    diagnostics = trace["cold"]
    routes = {
        POINTER: "osv-pointer",
        shared_records.BASE + "cache.json": "records-index",
        shared_records.BASE + "cache.sig": "records-signature",
    }

    def fetch(url, limit, etag=None):
        record = None
        if len(diagnostics) < 12:
            record = {
                "route": routes.get(url, "osv-release" if url.startswith(RELEASES) else "other"),
                # Identity of the source GET argument, not an observed wire URL
                # or a redirected/signed Location. Never retain the raw URL.
                "requestUrlSha256": hashlib.sha256(url.encode("utf-8")).hexdigest(),
                "requestEtagSha256Prefix": etag_digest(etag),
                "startedAt": utc_now(), "transport": [],
            }
            diagnostics.append(record)
        started = time.monotonic()
        try:
            data, tag = observed_get(url, limit, etag, record["transport"] if record is not None else [])
        except Exception as error:
            if record is not None:
                http = error if isinstance(error, HTTPError) else None
                record.update(outcome="ERROR", httpCode=http.code if http else None, errorType=type(error).__name__,
                              returnedEtagSha256Prefix=etag_digest(http.headers.get("ETag")) if http and http.headers else None)
                print(json.dumps({"profile": directory.name if directory.name in {"one", "two"} else "other",
                                  "stage": "fetch", "request": record}, separators=(",", ":")),
                      file=sys.stderr, flush=True)
            trace["status"] = "failed"
            raise
        if record is not None:
            record["elapsedMs"] = round((time.monotonic() - started) * 1000, 3)
            # The observer preserves the installed transport response and its actual status.
            record.update(outcome="NOT_MODIFIED" if data is None else "BODY",
                          httpCode=304 if data is None else (record["transport"][-1]["httpCode"] if record["transport"] else None),
                          returnedEtagSha256Prefix=etag_digest(tag),
                          bytes=len(data) if data is not None else 0,
                          bodySha256=hashlib.sha256(data).hexdigest() if data is not None else None)
        requests.append((url, bool(etag), len(data) if data is not None else 0))
        return data, tag

    tag = refresh(directory / "osv", fetch)
    shared_records.refresh(directory / "records", fetch)
    evidence = shared_records.lookup(directory / "records", "react-dom", "18.2.0", "18.3.1")
    if evidence["status"] != "found" or evidence["authority"] != "ADVISORY_ONLY" or evidence["snapshotSource"] != "verified-pages":
        raise ValueError("Public example record unavailable")
    first = requests[:]
    cold_diagnostics = diagnostics[:]
    requests.clear()
    diagnostics = trace["warm"]
    trace["stage"] = "warm"
    second = refresh(directory / "osv", fetch)
    records_ready = shared_records.refresh(directory / "records", fetch)
    urls = [POINTER, shared_records.BASE + "cache.json"]
    trace["comparisons"] = classify_warm(cold_diagnostics, diagnostics)
    if tag != second or requests != [(url, True, 0) for url in urls]:
        trace["status"] = "failed"
        print(json.dumps({
            "profile": directory.name if directory.name in {"one", "two"} else "other",
            "stage": "warm",
            "osvEditionChanged": tag != second,
            "recordsReady": records_ready,
            "cold": cold_diagnostics,
            "warm": diagnostics,
        }, separators=(",", ":")), file=sys.stderr, flush=True)
        raise ValueError("Strict warm-cache gate failed; inspect retained transport and byte identities.")
    trace["status"] = "passed"
    trace["stage"] = "complete"
    trace["completedAt"] = utc_now()
    return tag, first, requests


def tamper_test(directory):
    def changed(url, limit, etag=None):
        if url.endswith("cache.json"):
            return b'{"schema":1,"revision":1,"history":[],"knowledge":[]}', '"unsigned"'
        if url.endswith("cache.sig"):
            return bytes(64), None
        raise AssertionError("Unexpected host or path")
    root = directory / "records"
    if shared_records.refresh(root, changed):
        raise ValueError("Modified snapshot was accepted")
    if shared_records.lookup(root, "react-dom", "18.2.0", "18.3.1")["snapshotSource"] != "bundled":
        raise ValueError("Expected the packaged snapshot")
    if not shared_records.refresh(root):
        raise ValueError("Failed to recover from rejected snapshot")


def check_public_advisory_fallback(work):
    from deploom_mcp.server import get_upgrade_plan_tool

    project = work / "lodash-demo"
    project.mkdir()
    manifest = {"name": "deploom-public-demo", "version": "1.0.0", "dependencies": {"lodash": "4.17.20"}}
    (project / "package.json").write_text(json.dumps(manifest))
    (project / "package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": {
        "": manifest, "node_modules/lodash": {"version": "4.17.20",
        "resolved": "https://registry.npmjs.org/lodash/-/lodash-4.17.20.tgz"}}}))
    with patch.dict("os.environ", {"DEPLOOM_MCP_OSV_DIR": str(work / "empty-osv"),
                                   "DEPLOOM_MCP_STATE_DIR": str(work / "planner-state"),
                                   "DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE": "1",
                                   "DEPLOOM_MCP_PUBLIC_ADVISORY_FALLBACK": "1"}):
        result = asyncio.run(get_upgrade_plan_tool(str(project.resolve()), registry="https://registry.npmjs.org",
                                                   use_system_proxy=False, deadline_seconds=90))
    payload = result.structured_content
    if not payload or not payload.get("ok"):
        raise ValueError("Public fallback plan failed")
    row, = (d for d in payload["dependencies"] if d["package"] == "lodash")
    evidence = row["evidence"]["currentSecurityEvidence"]
    if (evidence["status"] != "ASSESSED" or evidence["source"] != "REGISTRY_BULK_ADVISORY"
            or evidence["osvReason"] != "SNAPSHOT_UNAVAILABLE" or evidence["findingCount"] < 1):
        raise ValueError(f"Expected public registry evidence for lodash@4.17.20: {evidence}")
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    work = parser.parse_args().work
    if work.exists():
        parser.error("work directory must be new")
    receipt_path = work.with_name(work.name + "-receipt.json")
    if receipt_path.exists():
        parser.error("The retained receipt path must be new")
    receipt = {"schema": 1, "status": "running", "startedAt": utc_now(), "profiles": [],
               "identity": {"python": sys.version.split()[0], "mcp": importlib.metadata.version("deploom-mcp"),
                            "probeSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                            "publicCacheSha256": hashlib.sha256(Path(public_cache.__file__).read_bytes()).hexdigest(),
                            "sharedRecordsSha256": hashlib.sha256(Path(shared_records.__file__).read_bytes()).hexdigest(),
                            "sourceCommit": os.environ.get("GITHUB_SHA"), "workflowRunId": os.environ.get("GITHUB_RUN_ID"),
                            "workflowAttempt": os.environ.get("GITHUB_RUN_ATTEMPT")},
               "policy": {"strictEmpty304WarmGate": True, "automaticGateRetry": False}}
    try:
        first = probe(work / "one", receipt)
        second = probe(work / "two", receipt)
        if first != second:
            raise ValueError("Independent clients differed; inspect the retained receipt.")
        tamper_test(work / "two")
        result = {"tag": first[0], "coldBytes": [n for _, _, n in first[1]],
                  "warmBytes": [n for _, _, n in first[2]], "profiles": 2,
                  "rejectedTamperedSnapshot": True,
                  "publicAdvisoryFallback": check_public_advisory_fallback(work.resolve())}
        receipt.update(status="passed", result=result)
        print(json.dumps(result))
    except BaseException as error:
        receipt.update(status="failed", errorType=type(error).__name__)
        raise
    finally:
        receipt["completedAt"] = utc_now()
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        receipt_path.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8")
