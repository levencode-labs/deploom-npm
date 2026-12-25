"""Measure an offline synthetic 20k-record signed publication and reader round-trip."""
import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from deploom_mcp import shared_records_v2, shared_records_v3, shared_records_v4
from deploom_mcp.knowledge_contract_v2 import MAX_CORPUS_BYTES, validate_corpus
from evidence_scopes import annotate_corpus, canonical, record_digest
from shards_v2 import MAX_SHARD, MAX_TOTAL, write_shards
from shards_v3 import write_editions
from shards_v4 import build

COUNT = 20_000
REVISION = 71


def synthetic_inputs(trusted):
    rows = json.loads(Path("knowledge/v2/records.json").read_bytes())["records"]
    template = next(row for row in rows if row["id"] == "apollo4-react-entrypoints")
    scopes = json.loads(Path("knowledge/v3/evidence-scopes.json").read_bytes())["sources"]
    source = next(scope for scope in scopes if scope["source"] == template["evidence"]["source"])
    decision = next(item for item in source["records"] if item["id"] == template["id"])
    bindings = json.loads(Path("knowledge/v4/predicates.json").read_bytes())["bindings"]
    binding = next(item for item in bindings if item["id"] == template["id"])
    rows = [dict(template, id=f"test-only-scale-{index:05}",
                 summary=f"Synthetic publisher scale measurement {index:05} with retained fixture shape.")
            for index in range(COUNT)]
    decisions = [dict(decision, id=row["id"], recordSha256=record_digest(row)) for row in rows]
    one = annotate_corpus(canonical({"schema": 2, "records": rows[:1]}),
                          canonical({"schema": 1, "sources": [dict(source, records=decisions[:1])]}),
                          trusted_commit=trusted)
    scoped = json.loads(one)["records"][0]
    predicates = canonical({"schema": 1, "bindings": [dict(binding, id=scoped["id"],
                                                            scopedRecordSha256=record_digest(scoped))]})
    ledger = {"schema": 1, "sources": [dict(source, records=decisions)]}
    return rows, json.dumps(ledger, indent=4).encode(), predicates


def sign_index(directory, edition, pin, env):
    subprocess.run(["node", f"cache/sign-shards-{edition}.cjs", str(directory / "index.json"),
                    str(directory / "index.sig"), str(pin)], check=True, env=env, timeout=30)


def sign_candidate(directory, edition, pin, env):
    sign_index(directory, edition, pin, env)
    index, statement = directory / "index.json", directory / "freshness.json"
    subprocess.run(["node", "cache/knowledge-freshness.cjs", "prepare", str(index), str(statement),
                    str(int(time.time()))], check=True, timeout=30)
    subprocess.run(["node", "cache/knowledge-freshness.cjs", "sign", str(index), str(statement),
                    str(directory / "freshness.sig"), str(pin)], check=True, env=env, timeout=30)


def read_candidate(reader, directory, cache, expected, rows):
    def read(name, limit):
        with (directory / name).open("rb") as stream:
            raw = stream.read(limit + 1)
        assert len(raw) <= limit
        return raw

    started = time.perf_counter()
    assert reader.refresh_from_mirror(cache, read)
    installed = time.perf_counter()
    index = reader.verified_index(read("index.json", 2_000_000), read("index.sig", 64))
    assert index == expected
    assert reader.verified_freshness(read("freshness.json", 1024), read("freshness.sig", 64),
                                    read("index.json", 2_000_000), index)["revision"] == REVISION
    transition = rows[0]["verifiedTransitions"][0]
    found = reader.lookup(cache, rows[0]["package"], transition["from"], transition["to"])
    assert found["freshness"] == "FRESH" and found["status"] == "found"
    assert {row["id"] for row in found["knowledge"]} == {row["id"] for row in rows}
    assert all(row["matchStrength"] == "verified-exact-transition" for row in found["knowledge"])
    if reader.SCHEMA == 4:
        assert [row["id"] for row in found["knowledge"] if "predicateContract" in row] == [rows[0]["id"]]
    descriptors = [item for group in index["buckets"].values() for item in group]
    return {"shards": len(descriptors), "shardBytes": sum(item["bytes"] for item in descriptors),
            "indexBytes": (directory / "index.json").stat().st_size, "records": index["recordCount"],
            "refreshSeconds": round(installed - started, 3), "lookupSeconds": round(time.perf_counter() - installed, 3)}


def check_historical_reader(source, site, cache, pin):
    # The historical publisher pin reads v2 and v3 without the later lifetime API.
    script = """
import sys
from pathlib import Path
from unittest.mock import patch
from deploom_mcp import shared_records_v2 as v2, shared_records_v3 as v3
site, cache, pin = map(Path, sys.argv[1:])
for reader in (v2, v3):
    directory = site / f'v{reader.SCHEMA}'
    def read(name, limit):
        with (directory / name).open('rb') as stream:
            data = stream.read(limit + 1)
        assert len(data) <= limit
        return data
    with patch.object(v2, 'public_key_file', pin), patch('socket.getaddrinfo', side_effect=AssertionError('offline')):
        assert reader.refresh_from_mirror(cache, read)
        assert len(reader.lookup(cache, '@apollo/client', '3.9.5', '4.2.10')['knowledge']) == 20_000
"""
    subprocess.run([sys.executable, "-B", "-c", script, str(site), str(cache), str(pin)],
                   env=dict(os.environ, PYTHONPATH=str(source.resolve())), check=True, timeout=60)


def reject_large_signed_index(site, cache, pin, env):
    directory = site / "oversized-index"
    directory.mkdir()
    descriptors = []
    for number in range(MAX_TOTAL // MAX_SHARD + 1):
        digest = f"{number:064x}"
        descriptors.append({"path": f"shards/00/{digest}.json", "sha256": digest,
                            "bytes": MAX_SHARD, "records": 1})
    manifest = {"schema": 4, "revision": REVISION + 1, "sourceSha256": "0" * 64,
                "recordCount": len(descriptors), "buckets": {"00": descriptors}}
    (directory / "index.json").write_bytes(canonical(manifest))
    sign_index(directory, "v4", pin, env)

    def metadata_only(name, _limit):
        assert name in {"index.json", "index.sig"}, "Oversized signed index reached download"
        return (directory / name).read_bytes()

    database = cache / shared_records_v4.DB
    before = database.stat().st_mtime_ns
    assert not shared_records_v4.refresh_from_mirror(cache, metadata_only)
    assert database.stat().st_mtime_ns == before


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy-consumer", type=Path, required=True, help="Pinned historical MCP src directory")
    args = parser.parse_args()
    if not __debug__ or os.environ.get("DEPLOOM_RECORDS_SIGNING_KEY"):
        raise RuntimeError("Scale measurements require assertions and exclusively ephemeral signing credentials")
    trusted = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, timeout=10).strip()
    rows, ledger, predicates = synthetic_inputs(trusted)
    corpus = (json.dumps({"schema": 2, "records": rows}, indent=2) + "\n").encode()
    assert len(corpus) > MAX_CORPUS_BYTES and len(ledger) > 8_000_000
    try:
        validate_corpus(corpus)
    except ValueError as exc:
        assert "corpus bytes" in str(exc)
    else:
        raise AssertionError("Existing private/legacy corpus validation admitted oversized input")
    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    env = dict(os.environ, DEPLOOM_RECORDS_SIGNING_KEY=base64.b64encode(private).decode("ascii"))
    endpoints = {(row["package"], version) for row in rows for version in row["verifiedTransitions"][0].values()}

    identity_checks = 0

    def retained_identity(package, version):
        nonlocal identity_checks
        assert (package, version) in endpoints
        identity_checks += 1
        return True

    with tempfile.TemporaryDirectory() as temporary, patch("socket.getaddrinfo", side_effect=AssertionError("offline")):
        scratch = Path(temporary)
        site, cache = scratch / "site", scratch / "cache"
        pin = scratch / "test-public.hex"
        pin.write_text(key.public_key().public_bytes_raw().hex(), encoding="ascii")
        started = time.perf_counter()
        with patch("shards_v2.public_version", new=retained_identity):
            editions = write_editions(corpus, ledger, site, revision=REVISION, trusted_commit=trusted)
            editions["v4"] = build(corpus, ledger, predicates, site, revision=REVISION, trusted_commit=trusted)
            assert identity_checks == 6 * COUNT
        result = {"legacyCorpusBytes": len(corpus), "reviewLedgerBytes": len(ledger),
                  "buildSeconds": round(time.perf_counter() - started, 3), "editions": {}}
        with patch.object(shared_records_v2, "public_key_file", pin):
            for reader in (shared_records_v2, shared_records_v3, shared_records_v4):
                edition = f"v{reader.SCHEMA}"
                sign_candidate(site / edition, edition, pin, env)
                result["editions"][edition] = read_candidate(reader, site / edition, cache, editions[edition], rows)
            reject_large_signed_index(site, cache, pin, env)
        check_historical_reader(args.legacy_consumer, site, scratch / "historical", pin)
        bloated = [dict(row, summary=row["summary"] + " " + "x" * 600) for row in rows]
        raw = canonical({"schema": 2, "records": bloated})
        try:
            write_shards(raw, site / "oversized-edition", revision=REVISION)
        except ValueError as exc:
            assert "download budget" in str(exc)
        else:
            raise AssertionError("Publisher created an edition outside the historical download budget")
        assert not (site / "oversized-edition").exists()
        result.update(historicalV2V3="PASS", oversizedPublisherBytes=len(raw),
                      oversizedPublisher="REFUSED", oversizedSignedIndex="REFUSED", privateCorpus="REFUSED")
        print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
