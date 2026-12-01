"""Read deployed public data twice on independent packaged clients and count bytes."""
import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from deploom_mcp.public_cache import POINTER, RELEASES, get, refresh
from deploom_mcp import shared_records


def etag_digest(value):
    if not isinstance(value, str) or not value:
        return None
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()[:16]


def probe(directory):
    requests = []
    diagnostics = []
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
                "requestEtagSha256Prefix": etag_digest(etag),
            }
            diagnostics.append(record)
        try:
            data, tag = get(url, limit, etag)
        except Exception as error:
            if record is not None:
                http = error if isinstance(error, HTTPError) else None
                record.update(outcome="ERROR", httpCode=http.code if http else None, errorType=type(error).__name__,
                              returnedEtagSha256Prefix=etag_digest(http.headers.get("ETag")) if http and http.headers else None)
                print(json.dumps({"profile": directory.name if directory.name in {"one", "two"} else "other",
                                  "stage": "fetch", "request": record}, separators=(",", ":")),
                      file=sys.stderr, flush=True)
            raise
        if record is not None:
            # A body response does not carry an HTTP status in the installed get() API.
            record.update(outcome="NOT_MODIFIED" if data is None else "BODY",
                          httpCode=304 if data is None else None,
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
    diagnostics.clear()
    second = refresh(directory / "osv", fetch)
    records_ready = shared_records.refresh(directory / "records", fetch)
    urls = [POINTER, shared_records.BASE + "cache.json"]
    if tag != second or requests != [(url, True, 0) for url in urls]:
        print(json.dumps({
            "profile": directory.name if directory.name in {"one", "two"} else "other",
            "stage": "warm",
            "osvEditionChanged": tag != second,
            "recordsReady": records_ready,
            "cold": cold_diagnostics,
            "warm": diagnostics,
        }, separators=(",", ":")), file=sys.stderr, flush=True)
        raise ValueError("The warm client fetched changed data. Rerun if the release advanced.")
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
    first = probe(work / "one")
    second = probe(work / "two")
    if first != second:
        raise ValueError("Independent clients differed. Rerun if the release advanced.")
    tamper_test(work / "two")
    print(json.dumps({"tag": first[0], "coldBytes": [n for _, _, n in first[1]],
                      "warmBytes": [n for _, _, n in first[2]], "profiles": 2,
                      "rejectedTamperedSnapshot": True,
                      "publicAdvisoryFallback": check_public_advisory_fallback(work.resolve())}))
