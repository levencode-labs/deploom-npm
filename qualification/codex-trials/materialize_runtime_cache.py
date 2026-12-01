"""Import real signed Pages artifacts using the installed candidate, without network.

Run with the accepted portable runtime: python -I -B materialize_runtime_cache.py.
This proves local materialization, not live publication or project acceptance.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import time


QUERIES = (
    ("chalk", "4.1.2", "5.6.2"),
    ("commander", "4.1.1", "7.0.0"),
    ("express", "4.18.1", "5.2.1"),
    ("prettier", "2.8.8", "3.0.0"),
    ("zod", "3.25.76", "4.6.7"),
    ("typescript", "5.9.2", "6.0.3"),
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def local_reader(directory):
    directory = directory.resolve(strict=True)

    def read(name, limit):
        target = (directory / name).resolve(strict=True)
        if not target.is_relative_to(directory) or not target.is_file():
            raise ValueError("ARTIFACT_PATH_INVALID")
        with target.open("rb") as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError("ARTIFACT_SIZE_INVALID")
        return data

    return read


def materialize_osv(pages, source, target, *, expected_tag=None, expected_sha256=None):
    from deploom_mcp import public_cache

    pointer_raw = local_reader(pages / "v1")("osv.json", 4096)
    pointer = json.loads(pointer_raw)
    tag = pointer["tag"]
    if (type(pointer.get("schema")) is not int or pointer["schema"] != 1
            or not isinstance(tag, str) or not re.fullmatch(r"osv-[0-9]{1,12}-[a-f0-9]{16}", tag)
            or pointer.get("manifest") != public_cache.RELEASES + tag + "/manifest.json"
            or not isinstance(pointer.get("sha256"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", pointer["sha256"])):
        raise ValueError("OSV_POINTER_INVALID")
    if expected_tag is not None and tag != expected_tag:
        raise ValueError("OSV_TAG_PIN_MISMATCH")
    read = local_reader(source)
    manifest_raw = read("manifest.json", 8192)
    if sha256(manifest_raw) != pointer["sha256"]:
        raise ValueError("OSV_ORIGINAL_MANIFEST_DIGEST_MISMATCH")
    manifest = json.loads(manifest_raw)
    public_cache.manifest_fields(manifest, tag, {})
    if expected_sha256 is not None and manifest["sha256"] != expected_sha256:
        raise ValueError("OSV_DIGEST_PIN_MISMATCH")
    if (source / "active.json").is_file():
        # A previously installed database has no original compressed bytes.
        # Preserve its real manifest and verify the production cache contract.
        active_raw = read("active.json", 16384)
        active = json.loads(active_raw)
        public_cache.manifest_fields(active, tag, {})
        if (any(active.get(key) != value for key, value in manifest.items())
                or set(active) - set(manifest) - {"databaseSha256", "pointerETag"}):
            raise ValueError("OSV_RETAINED_MANIFEST_DIFFERS_FROM_ORIGINAL")
        if not public_cache.usable(source, active):
            raise ValueError("OSV_RETAINED_DATABASE_INVALID")
        name = manifest["sha256"] + ".sqlite"
        shutil.copyfile(source / name, target / name)
        (target / "active.json").write_bytes(active_raw)
        origin = "PREVIOUSLY_VERIFIED_INSTALLED_CACHE"
    else:
        # The pointer and both release assets are original downloaded bytes.
        # refresh validates pointer->manifest->compressed DB->SQLite itself.
        release = public_cache.RELEASES + tag + "/"

        def fetch(url, limit, etag=None):
            if url == public_cache.POINTER:
                raw = pointer_raw
            elif url == release + "manifest.json":
                raw = manifest_raw
            elif url == release + manifest["asset"]:
                return read(manifest["asset"], limit), None
            else:
                raise ValueError("OSV_UNEXPECTED_FETCH")
            if len(raw) > limit:
                raise ValueError("ARTIFACT_SIZE_INVALID")
            return raw, None

        if public_cache.refresh(target, fetch=fetch) != tag:
            raise ValueError("OSV_INSTALLED_EDITION_MISMATCH")
        origin = "ORIGINAL_RELEASE_ASSETS"
    return {"input": origin, "pointerSha256": sha256(pointer_raw),
            "manifestSha256": sha256(manifest_raw), "tag": tag, "sha256": manifest["sha256"]}


def materialize(args):
    from deploom_mcp import knowledge_freshness, shared_records, shared_records_v2, shared_records_v3
    from deploom_mcp.installed_diagnostics import get_installed_state
    from deploom_mcp.shared_knowledge_batch import lookup_batch

    pages = args.pages.resolve(strict=True)
    osv_input = args.osv_input.resolve(strict=True)
    records, osv, output = (path.absolute() for path in (args.records, args.osv, args.output))
    for path in (records, osv, output):
        if path.exists() or path.is_symlink():
            raise ValueError("OUTPUT_ALREADY_EXISTS: " + str(path))
    if records == osv or records in osv.parents or osv in records.parents:
        raise ValueError("OUTPUT_DIRECTORIES_OVERLAP")

    legacy_read = local_reader(pages / "v1")
    legacy = shared_records.verified(legacy_read("cache.json", shared_records.LIMIT),
                                     legacy_read("cache.sig", 64))
    if legacy["revision"] != args.expected_revision:
        raise ValueError("V1_REVISION_PIN_MISMATCH")
    editions = {}
    for reader in (shared_records_v2, shared_records_v3):
        read = local_reader(pages / f"v{reader.SCHEMA}")
        raw, sig = read("index.json", shared_records_v2.INDEX_LIMIT), read("index.sig", 64)
        index = reader.verified_index(raw, sig)
        if index["revision"] != args.expected_revision or index["recordCount"] != args.expected_records:
            raise ValueError("KNOWLEDGE_REVISION_OR_COUNT_PIN_MISMATCH")
        if reader.SCHEMA == 3 and sha256(raw) != args.expected_index_sha256:
            raise ValueError("V3_INDEX_DIGEST_PIN_MISMATCH")
        freshness_raw, freshness_sig = read("freshness.json", 1024), read("freshness.sig", 64)
        statement = reader.verified_freshness(freshness_raw, freshness_sig, raw, index)
        knowledge_freshness.current(statement, time.time())
        editions[f"v{reader.SCHEMA}"] = {
            "revision": index["revision"], "records": index["recordCount"],
            "sourceSha256": index["sourceSha256"], "indexSha256": sha256(raw),
            "freshnessSha256": sha256(freshness_raw), "freshnessSignatureSha256": sha256(freshness_sig),
            "issuedAt": statement["issuedAt"], "expiresAt": statement["expiresAt"],
        }
    if any(editions["v2"][key] != editions["v3"][key] for key in ("issuedAt", "expiresAt")):
        raise ValueError("SIGNED_FRESHNESS_WINDOWS_DIFFER")

    records.mkdir(parents=True, exist_ok=False)
    osv.mkdir(parents=True, exist_ok=False)

    def legacy_fetch(url, limit, etag=None):
        if url not in (shared_records.BASE + "cache.json", shared_records.BASE + "cache.sig"):
            raise ValueError("V1_UNEXPECTED_FETCH")
        return legacy_read(url.rsplit("/", 1)[1], limit), None

    if not shared_records.refresh(records, fetch=legacy_fetch):
        raise ValueError("V1_INSTALLED_READER_REJECTED_ARTIFACT")
    for reader in (shared_records_v2, shared_records_v3):
        if not reader.refresh_from_mirror(records, local_reader(pages / f"v{reader.SCHEMA}")):
            raise ValueError(f"V{reader.SCHEMA}_INSTALLED_READER_REJECTED_ARTIFACT")
    osv_identity = materialize_osv(pages, osv_input, osv, expected_tag=args.expected_osv_tag,
                                   expected_sha256=args.expected_osv_sha256)
    state = get_installed_state(osv_root=osv, records_root=records)
    if (state.get("ok") is not True or state.get("status") != "READY"
            or set(state.get("sources", {})) != {"osv", "knowledgeV1", "knowledgeV2", "knowledgeV3"}
            or any(row.get("status") != "READY" for row in state["sources"].values())):
        raise ValueError("INSTALLED_RUNTIME_AND_ALL_SOURCES_NOT_READY: " + json.dumps({
            "runtime": state.get("runtime", {}).get("status"), "sources": state.get("sources")}))
    for schema in (2, 3):
        actual = state["sources"][f"knowledgeV{schema}"]
        expected = editions[f"v{schema}"]
        if (actual.get("freshness") != "FRESH" or actual.get("sha256") != expected["indexSha256"]
                or actual.get("revision") != args.expected_revision
                or actual.get("records") != args.expected_records
                or any(actual.get(key) != expected[key] for key in ("issuedAt", "expiresAt"))):
            raise ValueError("INSTALLED_KNOWLEDGE_PIN_OR_FRESHNESS_MISMATCH")
    requests = [{"package": package, "from_version": start, "to_version": target, "package_manager": "npm"}
                for package, start, target in QUERIES]
    batch = lookup_batch(records, requests)
    if (batch.get("ok") is not True or batch.get("status") != "ready" or batch.get("freshness") != "FRESH"
            or batch.get("snapshotSchema") != 3 or batch.get("snapshotRevision") != args.expected_revision
            or batch.get("snapshotSha256") != args.expected_index_sha256
            or len(batch.get("results", [])) != len(QUERIES)
            or any(row.get("status") != "found" or row.get("matchingRecordCount", 0) < 1
                   for row in batch["results"])):
        raise ValueError("INSTALLED_V3_BATCH_PROOF_FAILED")

    # Bind the actual committed SQLite edition, retaining the original bytes.
    with closing(sqlite3.connect((records / shared_records_v3.DB).resolve().as_uri() + "?mode=ro&immutable=1",
                                 uri=True)) as db:
        raw, sig = db.execute("SELECT raw,sig FROM edition WHERE id=1").fetchone()
        freshness_raw, freshness_sig = knowledge_freshness.stored_pair(db)
    if sha256(raw) != args.expected_index_sha256:
        raise ValueError("COMMITTED_V3_BINDING_MISMATCH")
    for name, value in (("index.json", raw), ("index.sig", sig),
                        ("freshness.json", freshness_raw), ("freshness.sig", freshness_sig)):
        (records / ("v3-" + name)).write_bytes(value)
    return {
        "schema": 1, "kind": "offline-runtime-cache-materialization", "status": "READY",
        "scope": "LOCAL_MATERIALIZATION", "publicNetworkRequests": 0,
        "livePublication": "NOT_CHECKED", "requiresProjectVerification": True,
        "runtime": {key: state["runtime"].get(key) for key in
                    ("mcpVersion", "coreVersion", "coreRevision", "coreIntegrity", "loadingSource")},
        "knowledge": {"v1": {"revision": legacy["revision"], "signatureVerified": True}, **editions},
        "osv": {**osv_identity, "databaseSha256": state["sources"]["osv"]["databaseSha256"]},
        "sources": state["sources"],
        "batch": {"snapshotSchema": 3, "snapshotRevision": args.expected_revision,
                  "snapshotSha256": args.expected_index_sha256, "freshness": batch["freshness"],
                  "queries": [{key: row[key] for key in
                              ("package", "from_version", "to_version", "package_manager", "status", "matchingRecordCount")}
                              for row in batch["results"]]},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pages", "records", "osv", "osv-input", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--expected-index-sha256", required=True, help="Exact signed v3 index byte SHA256")
    parser.add_argument("--expected-revision", type=int, required=True)
    parser.add_argument("--expected-records", type=int, required=True)
    parser.add_argument("--expected-osv-tag")
    parser.add_argument("--expected-osv-sha256")
    args = parser.parse_args(argv)
    if (not re.fullmatch(r"[a-f0-9]{64}", args.expected_index_sha256)
            or args.expected_revision < 25 or args.expected_records < 1
            or args.expected_osv_sha256 is not None and not re.fullmatch(r"[a-f0-9]{64}", args.expected_osv_sha256)):
        parser.error("Invalid expected cache identity")

    attempts = []

    def no_network(event, _args):
        if event.startswith("socket."):
            attempts.append(event)
            raise RuntimeError("NETWORK_DISABLED_DURING_MATERIALIZATION")

    sys.addaudithook(no_network)
    report = materialize(args)
    if attempts:
        raise RuntimeError("NETWORK_WAS_ATTEMPTED_DURING_MATERIALIZATION")
    # No success report is written until every installed production gate passes.
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "revision": args.expected_revision,
                      "records": args.expected_records, "publicNetworkRequests": 0}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
