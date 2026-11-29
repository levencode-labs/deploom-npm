"""Qualify signed historical knowledge through the exact installed Codex launcher."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import closing
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit

FIXTURE_COMMIT = "f0ae15c4c178495b28f194695a558444de8fbf72"
FIXTURE_PATH = "tests/fixtures/reaudit-batch-revision-67.json"
FIXTURE_SHA256 = "df7567314481c6d320a8c713a6c4bf36171b8c11122f064b22db83db2f17155a"
PUBLISHER_COMMIT = "c54e025418e44c9f8f858628cd6fc1b170e6fb5e"
INDEX_SHA256 = "d9e8c0f3f08539005d8282d5ef6109a9e54cc27213899096444fb72058a3c972"
DATABASE = "signed-records-v3.sqlite"
CACHE = {"DEPLOOM_MCP_LOCAL_CACHE_ONLY": "1"}
DISABLED = {"DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE": "1"}
MIRROR = {"DEPLOOM_MCP_RECORDS_MIRROR_ONLY": "1"}


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def materialize(fixture_repo, site, work):
    from installed import same

    fixture_bytes = subprocess.check_output(["git", "-C", str(fixture_repo), "show",
                                             f"{FIXTURE_COMMIT}:{FIXTURE_PATH}"])
    same(hashlib.sha256(fixture_bytes).hexdigest(), FIXTURE_SHA256, "fixture SHA-256")
    fixture = json.loads(fixture_bytes)
    same(fixture["publisherCommit"], PUBLISHER_COMMIT, "historical publisher commit")
    queries = fixture["queries"]
    same(len(queries), 32, "original transitions")
    index_bytes = (site / "index.json").read_bytes()
    same(hashlib.sha256(index_bytes).hexdigest(), INDEX_SHA256, "historical index SHA-256")
    index = json.loads(index_bytes)
    same((index["schema"], index["revision"]), (3, 67), "historical index schema/revision")
    buckets = sorted({hashlib.sha256(q["package"].encode("ascii")).hexdigest()[:2] for q in queries})
    paths = [d for bucket in buckets for d in index["buckets"][bucket]]
    signature = bytes.fromhex(fixture["signatureHex"])
    same(len(signature), 64, "detached Ed25519 signature length")
    good = work / "signed"
    good.mkdir()
    with closing(sqlite3.connect(good / DATABASE)) as db, db:
        db.execute("CREATE TABLE edition(id INTEGER PRIMARY KEY, raw BLOB, sig BLOB, checked INTEGER)")
        db.execute("CREATE TABLE shard(path TEXT PRIMARY KEY, data BLOB)")
        db.execute("INSERT INTO edition VALUES(1,?,?,0)", (index_bytes, signature))
        for descriptor in paths:
            name = descriptor["path"]
            data = (site / name).read_bytes()
            same((hashlib.sha256(data).hexdigest(), len(data)),
                 (descriptor["sha256"], descriptor["bytes"]), "requested shard identity")
            db.execute("INSERT INTO shard VALUES(?,?)", (name, data))
    bad_signature = work / "bad-signature"
    shutil.copytree(good, bad_signature)
    changed = bytes([signature[0] ^ 1]) + signature[1:]
    with closing(sqlite3.connect(bad_signature / DATABASE)) as db, db:
        db.execute("UPDATE edition SET sig=? WHERE id=1", (changed,))
    missing_shard = work / "missing-shard"
    shutil.copytree(good, missing_shard)
    with closing(sqlite3.connect(missing_shard / DATABASE)) as db, db:
        db.execute("DELETE FROM shard WHERE path=?", (paths[0]["path"],))
    query_file = work / "queries.json"
    query_file.write_bytes(fixture_bytes)
    return query_file, good, bad_signature, missing_shard, len(buckets), len(paths)


async def client(node, launcher, query_file, positive):
    from mcp import ClientSession, StdioServerParameters, stdio_client

    async def call(session, name, arguments):
        response = await session.call_tool(name, arguments)
        parsed = json.loads(response.content[0].text)
        if response.structured_content is not None and response.structured_content != parsed:
            raise ValueError("text and structured tool results differ")
        diagnostic_unknown = (name == "get_installed_state" and parsed.get("kind") == "installed-state"
                              and parsed.get("status") == "UNKNOWN" and parsed.get("ok") is False)
        if bool(response.is_error) != diagnostic_unknown:
            raise ValueError(f"{name} unexpected MCP status: {parsed.get('status')}")
        return parsed, len(response.model_dump_json(by_alias=True, exclude_none=True).encode("utf-8"))

    server = StdioServerParameters(command=node, args=[launcher], env=dict(os.environ))
    async with asyncio.timeout(60), stdio_client(server) as (rx, tx), ClientSession(rx, tx) as session:
        await session.initialize()
        queries = json.loads(Path(query_file).read_bytes())["queries"]
        response, result_bytes = await call(session, "get_shared_migration_knowledge_batch", {"transitions": queries})
        rows = response.get("results", [])
        summary = {k: response.get(k) for k in ("status", "snapshotSource", "snapshotSchema",
                                                "snapshotRevision", "snapshotSha256")}
        summary.update(resultBytes=result_bytes, results=len(rows),
                       statuses=sorted({row["status"] for row in rows}),
                       matchingQueries=sum(bool(row["matchingCount"]) for row in rows),
                       recommendations=sum(row["matchingCount"] for row in rows),
                       displayedQueries=sum(bool(row["knowledge"]) for row in rows))
        if positive:
            row = next(row for row in rows if row["knowledge"])
            record = row["knowledge"][0]
            detail, _ = await call(session, "get_shared_migration_evidence",
                                   {**row["evidenceRequest"], "record_id": record["recordId"]})
            summary["reopenedDetail"] = {
                "status": detail["status"], "snapshotSha256": detail["snapshotSha256"],
                "sameRecord": detail["knowledge"][0]["recordId"] == record["recordId"],
                "sameSourceCommit": detail["knowledge"][0]["sourceCommit"] == record["sourceCommit"],
            }
            state, _ = await call(session, "get_installed_state", {})
            summary["runtime"] = {k: state["runtime"][k]
                                  for k in ("status", "mcpVersion", "coreRevision", "installedWheel")}
            summary["diagnosticCoverage"] = {
                "status": state["status"], "osv": state["sources"]["osv"]["status"],
                "fullKnowledgeEdition": state["sources"]["knowledgeV3"]["status"],
            }
            summary["knowledgePolicy"] = {k: state["knowledgePolicy"][k]
                                          for k in ("cachedKnowledgeEnabled", "mirrorOnly")}
        return summary


def qualification(args, report, work):
    from installed import (CANDIDATE, CANDIDATE_MCP, EXPECTED_CORE, NODE, base,
                           configure, inspect_active, install, profile_env, run, same)

    archive_hash = file_digest(args.archive)
    same(archive_hash, args.archive_sha256, "qualified CLI archive SHA-256")
    report["archiveSha256"] = archive_hash
    queries, good, bad_signature, missing_shard, buckets, shards = materialize(args.fixture_repo, args.site, work)
    report.update(indexSha256=INDEX_SHA256, fixtureSha256=FIXTURE_SHA256, publisherCommit=PUBLISHER_COMMIT,
                  requestedBuckets=buckets, requestedShards=shards)
    receipts = report["modes"] = {}
    requests = report["proxyObservedRequests"] = []

    class Reject(BaseHTTPRequestHandler):
        def rejected(self):
            address = "//" + self.path if self.command == "CONNECT" else self.path
            requests.append({"phase": report["phase"], "method": self.command, "host": urlsplit(address).hostname})
            self.send_error(503)
        do_CONNECT = do_GET = do_POST = rejected

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Reject) as monitor:
        watcher = Thread(target=monitor.serve_forever, daemon=True)
        watcher.start()
        try:
            report["phase"] = "offline-install-setup"
            home = work / "home"
            home.mkdir()
            env = profile_env(home, f"http://127.0.0.1:{monitor.server_port}")
            package = install(args.archive, work / "candidate", home, env, CANDIDATE)
            configure(package, home, env)
            python = inspect_active(home, CANDIDATE)
            launcher = base(home) / "clients/codex/launch.cjs"
            defaults = {k: v for k, v in env.items() if k not in {
                *CACHE, *DISABLED, *MIRROR, "DEPLOOM_MCP_MIGRATION_OFFLINE", "DEPLOOM_MCP_KNOWLEDGE_DISABLED"}
                and not k.startswith("DEPLOOM_MCP_PRIVATE_")}
            for mode, root, expected, settings in (
                ("cache-only", good, "ready", CACHE),
                ("mirror-only", good, "ready", {**MIRROR, **DISABLED}),
                ("explicit-external-disable", good, "disabled-by-policy", {**CACHE, **DISABLED}),
                ("explicit-knowledge-disable", good, "disabled-by-policy",
                 {**CACHE, **MIRROR, "DEPLOOM_MCP_KNOWLEDGE_DISABLED": "1"}),
                ("invalid-signature", bad_signature, "snapshot-unavailable", CACHE),
                ("requested-shard-missing", missing_shard, "snapshot-unavailable", CACHE),
            ):
                report["phase"] = mode
                initial = file_digest(root / DATABASE)
                selected = {**defaults, **settings, "DEPLOOM_MCP_RECORDS_DIR": str(root)}
                positive = expected == "ready"
                output = run([python, "-I", "-B", __file__, "client", NODE, launcher, queries,
                              "ready" if positive else "unavailable"], selected, home)
                receipt = receipts[mode] = json.loads(output.stdout)
                same(receipt["status"], expected, f"{mode} status")
                same(receipt["results"], 32, f"{mode} returned transitions")
                if positive:
                    same((receipt["snapshotSource"], receipt["snapshotSchema"], receipt["snapshotRevision"],
                          receipt["snapshotSha256"], receipt["matchingQueries"], receipt["recommendations"]),
                         ("verified-pages", 3, 67, INDEX_SHA256, 32, 55), f"{mode} signed lookup")
                    same(receipt["reopenedDetail"], {"status": "found", "snapshotSha256": INDEX_SHA256,
                         "sameRecord": True, "sameSourceCommit": True}, f"{mode} pinned detail")
                    same(receipt["runtime"], {"status": "READY", "mcpVersion": CANDIDATE_MCP, "coreRevision": EXPECTED_CORE,
                         "installedWheel": True}, f"{mode} runtime")
                    # Whole-edition readiness requires all shards and OSV; the batch requires these 30 shards.
                    same(receipt["diagnosticCoverage"], {"status": "UNKNOWN", "osv": "UNKNOWN",
                         "fullKnowledgeEdition": "UNKNOWN"}, f"{mode} local-only diagnostic coverage")
                    same(receipt["knowledgePolicy"], {"cachedKnowledgeEnabled": True,
                         "mirrorOnly": mode == "mirror-only"}, f"{mode} effective launcher policy")
                else:
                    same((receipt["snapshotSource"], receipt["matchingQueries"], receipt["displayedQueries"],
                          receipt["statuses"]), ("none", 0, 0, [expected]), f"{mode} rejected lookup")
                same(file_digest(root / DATABASE), initial, f"{mode} database unchanged")
                same(sorted(p.name for p in root.iterdir()), [DATABASE], f"{mode} no SQLite sidecars or fallback")
                receipt["databaseUnchanged"] = True
        finally:
            monitor.shutdown()
            watcher.join(timeout=5)
    same(requests, [], "external proxy requests")


def main():
    if len(sys.argv) == 6 and sys.argv[1] == "client":
        print(json.dumps(asyncio.run(client(*sys.argv[2:5], sys.argv[5] == "ready"))))
        return

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "postmerge-cli"))
    from installed import dump, egress_boundary

    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("archive", "fixture-repo", "site", "out"):
        parser.add_argument(f"--{option}", required=True, type=Path)
    parser.add_argument("--archive-sha256", required=True)
    parser.add_argument("--egress", required=True, choices=("linux-loopback-only", "macos-loopback-only", "proxy-observed"))
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report = {"status": "FAILED", "scope": "NONPUBLISHING_INSTALLED_QUALIFICATION",
              "egressBoundary": args.egress, "phase": "verification"}
    try:
        egress_boundary(args.egress)
        with TemporaryDirectory(prefix="cli-signed-", dir=args.out.parent.resolve()) as work:
            qualification(args, report, Path(work))
        report["status"] = "PASS"
    except Exception as error:
        report["error"] = str(error)
        raise
    finally:
        dump(args.out, report)
        print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
