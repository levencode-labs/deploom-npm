"""Offline corpus -> production signers -> old v2 and new v3 readers.

The retained source/receipt/input checks are real. Only the pre-existing live npm
identity probe is replaced: publication retains that gate, this parity test does
not repeat thousands of registry requests for already admitted records.
"""
import argparse
import base64
import copy
import hashlib
import json
import os
import subprocess
import tempfile
import sys
import time
from collections import Counter
from functools import partial
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from deploom_mcp import shared_records_v2, shared_records_v3
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cache"))
from evidence_scopes import annotate_corpus, canonical
from shards_v2 import write_shards
from shards_v3 import write_editions
from check_legacy_knowledge import check_stage_b_queries, check_v2_queries
import check_legacy_knowledge as lookup_checks

ROOT = Path(__file__).resolve().parents[1]


def check_signed_freshness(corpus, ledger, trusted, retained_identity, scratch, pin, signing_env):
    site = scratch / "time-bounded"
    with patch("shards_v2.public_version", side_effect=retained_identity) as metadata:
        editions = write_editions(corpus, ledger, site, revision=71, trusted_commit=trusted)
    assert metadata.call_count == len(json.loads(corpus)["records"]) * 4
    issued = int(time.time())
    result = {}
    with patch.object(shared_records_v2, "public_key_file", pin), patch(
        "socket.getaddrinfo", side_effect=AssertionError("The signed freshness test uses a file mirror only")
    ):
        for reader in (shared_records_v2, shared_records_v3):
            edition = f"v{reader.SCHEMA}"
            root = site / edition
            index = root / "index.json"
            statement = root / "freshness.json"
            signature = root / "freshness.sig"
            subprocess.run(["node", str(ROOT / f"cache/sign-shards-{edition}.cjs"),
                            str(index), str(root / "index.sig"), str(pin)],
                           env=signing_env, check=True, timeout=30)
            subprocess.run(["node", str(ROOT / "cache/knowledge-freshness.cjs"),
                            "prepare", str(index), str(statement), str(issued)], check=True, timeout=30)
            subprocess.run(["node", str(ROOT / "cache/knowledge-freshness.cjs"),
                            "sign", str(index), str(statement), str(signature), str(pin)],
                           env=signing_env, check=True, timeout=30)

            def read(name, maximum):
                raw = (root / name).read_bytes()
                assert len(raw) <= maximum
                return raw

            cache = scratch / f"{edition}-time-bounded-cache"
            assert reader.refresh_from_mirror(cache, read)
            publication = reader.verified_freshness(
                statement.read_bytes(), signature.read_bytes(), index.read_bytes(),
                reader.verified_index(index.read_bytes(), (root / "index.sig").read_bytes()))
            expires = issued + 7 * 86400
            assert (publication["issuedAt"], publication["expiresAt"]) == (issued, expires)
            assert publication["revision"] == editions[edition]["revision"] == 71
            for instant, expected in ((issued - 1, "NOT_YET_VALID"), (issued, "FRESH"),
                                      (expires - 1, "FRESH"), (expires, "EXPIRED")):
                with patch("time.time", return_value=instant):
                    hit = reader.lookup(cache, "react-dom", "18.2.0", "18.3.1")
                assert hit["freshness"] == expected, hit
                assert (hit["status"] == "found") == (expected == "FRESH"), hit

            def altered(name, limit):
                return bytes(64) if name == "freshness.sig" else read(name, limit)

            def missing(name, limit):
                if name == "freshness.json":
                    raise FileNotFoundError(name)
                return read(name, limit)

            assert not reader.refresh_from_mirror(scratch / f"{edition}-altered", altered)
            assert not reader.refresh_from_mirror(scratch / f"{edition}-missing", missing)
            result[edition] = {"indexSha256": publication["indexSha256"], "records": editions[edition]["recordCount"],
                               "issuedAt": issued, "expiresAt": expires, "altered": "REFUSED", "missing": "REFUSED"}
    return result


def verify_legacy_reader(interpreter, site, pin, corpus, environment, *, installed, signed=False, current_corpus=False):
    if not interpreter.is_absolute() or not interpreter.is_file():
        raise ValueError("Expected the operator-selected legacy interpreter")
    options = (["--signed-candidate"] if signed else []) + (["--installed"] if installed else [])
    if current_corpus:
        options.append("--current-corpus")
    subprocess.run([str(interpreter), str(ROOT / "ci/check_legacy_knowledge.py"), str(site),
                    str(pin), str(corpus), *options], env=environment, shell=False, check=True, timeout=60)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    legacy = parser.add_mutually_exclusive_group(required=True)
    legacy.add_argument("--legacy-consumer", type=Path)
    legacy.add_argument("--legacy-python", type=Path,
                        help="Interpreter with hash-pinned released 0.2.33 installed; no source PYTHONPATH")
    identity = parser.add_mutually_exclusive_group()
    identity.add_argument("--installed-lock", type=Path,
                        help="Require exact installed published Stage A runtime before parity testing")
    identity.add_argument("--candidate-wheel", type=Path,
                          help="Require the exact accepted installed CI wheel for the knowledge data gate only")
    parser.add_argument("--signed-freshness", action="store_true",
                        help="Require the new installed reader to verify a complete signed, time-bounded v2/v3 corpus")
    args = parser.parse_args()
    installed = None
    freshness_receipt = None
    receiving = {}
    if args.installed_lock:
        from installed_release_guard import check_installed
        installed = check_installed(args.installed_lock)
        if not args.legacy_python:
            raise ValueError("Installed parity requires a separately installed legacy reader")
    if args.candidate_wheel:
        from installed_knowledge_candidate import check_installed_candidate
        installed = check_installed_candidate(args.candidate_wheel)
        if not args.legacy_python:
            raise ValueError("Qualified data-reader parity requires a separately installed legacy reader")
    corpus_file = ROOT / "knowledge/v2/records.json"
    corpus = corpus_file.read_bytes()
    ledger = (ROOT / "knowledge/v3/evidence-scopes.json").read_bytes()
    from knowledge_trust import trusted_commit
    trusted = trusted_commit(ROOT)
    rows = json.loads(corpus)["records"]
    # Historical tag readback copies this driver into the old source tree. Its
    # old helper and corpus retain the original cohort and need no new keyword.
    current_contracts = any(row["id"].startswith("precodex-") for row in rows)
    if current_contracts:
        assert lookup_checks.uses_current_contracts(rows)
    identities = {(row["package"], item[version]) for row in rows for item in row["verifiedTransitions"]
                  for version in ("from", "to")}
    def retained_identity(package, version):
        assert (package, version) in identities, "Unadmitted identity reached the offline parity test"
        return True
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        site = scratch / "site"
        with patch("shards_v2.public_version", side_effect=retained_identity) as metadata:
            result = write_editions(corpus, ledger, site, revision=42, trusted_commit=trusted)
        assert metadata.call_count == len(rows) * 4  # Both exact endpoints in both editions.
        assert result["v2"]["recordCount"] == result["v3"]["recordCount"] == len(rows)
        assert result["v2"]["sourceSha256"] == hashlib.sha256(corpus).hexdigest()
        scoped = annotate_corpus(corpus, ledger, trusted_commit=trusted)
        assert result["v3"]["sourceSha256"] == hashlib.sha256(scoped).hexdigest()
        enriched = json.loads(scoped)["records"]
        for row in enriched:
            scope = row["evidenceScope"]
            assert scope["level"] != "UNKNOWN"
            assert (scope["archiveStatus"], scope["projectStatus"]) == ("UNKNOWN", "UNKNOWN")
            assert scope["conditionsRequired"] is True
            if "/npm-github-transitions-batch-" in row["evidence"]["source"]:
                assert scope["level"] == "source-pinned-metadata", row["id"]
        for raw, schema in ((scoped, 2), (corpus, 3)):
            try:
                write_shards(raw, scratch / "invalid", revision=42, edition_schema=schema)
            except ValueError:
                pass
            else:
                raise AssertionError("Evidence scopes leaked across edition schemas")

        key = Ed25519PrivateKey.generate()
        pkcs8 = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption())
        pin = scratch / "publisher.hex"
        pin.write_text(key.public_key().public_bytes(serialization.Encoding.Raw,
                                                    serialization.PublicFormat.Raw).hex())
        env = dict(os.environ, DEPLOOM_RECORDS_SIGNING_KEY=base64.b64encode(pkcs8).decode())
        for version in (2, 3):
            folder = site / f"v{version}"
            subprocess.run(["node", str(ROOT / f"cache/sign-shards-v{version}.cjs"),
                            str(folder / "index.json"), str(folder / "index.sig"), str(pin)],
                           env=env, check=True, timeout=30)
        replacement = copy.deepcopy(result["v2"])
        replacement["sourceSha256"] = "e" * 64
        (site / "v2/equal-revision.json").write_bytes(canonical(replacement))
        subprocess.run(["node", str(ROOT / "cache/sign-shards-v2.cjs"),
                        str(site / "v2/equal-revision.json"), str(site / "v2/equal-revision.sig"), str(pin)],
                       env=env, check=True, timeout=30)

        # The old interpreter process imports only the released strict v2 source.
        old_env = dict(os.environ)
        if args.legacy_consumer:
            old_env["PYTHONPATH"] = str(args.legacy_consumer.resolve() / "src")
        else:
            old_env.pop("PYTHONPATH", None)
        # Resolving a venv interpreter symlink would select the base interpreter.
        old_python = args.legacy_python.absolute() if args.legacy_python else Path(sys.executable)
        verify_legacy_reader(old_python, site, pin, corpus_file, old_env, installed=bool(args.legacy_python),
                             current_corpus=current_contracts)

        original_pin = shared_records_v2.public_key_file
        shared_records_v2.public_key_file = pin
        try:
            query_options = {"current_corpus": True} if current_contracts else {}
            current_v2_stage_b = check_v2_queries(site / "v2", scratch / "current-v2-only-client", intermediate=True,
                                                 **query_options)
            current = site / "v3"
            def read(path, limit):
                raw = (current / path).read_bytes()
                assert len(raw) <= limit
                return raw
            cache = scratch / "current-client"
            assert shared_records_v3.refresh_from_mirror(cache, read)
            index = shared_records_v3.verified_index(read("index.json", 2_000_000), read("index.sig", 64))
            all_rows = []
            for bucket, descriptors in index["buckets"].items():
                for desc in descriptors:
                    all_rows.extend(shared_records_v3.verified_shard(read(desc["path"], desc["bytes"]), desc, bucket))
            assert sorted(all_rows, key=lambda row: row["id"]) == sorted(enriched, key=lambda row: row["id"])
            for package, before, after, expected_id, level in (
                ("minimatch", "3.0.0", "7.0.0", "github-b001-minimatch-3.0.0-7.0.0", "source-pinned-metadata"),
                ("typescript", "5.9.2", "6.0.3", "typescript6-baseurl-alias", "typecheck"),
                ("react-markdown", "9.0.3", "10.0.0", "react-markdown10-classname-wrapper", "fixture-behavior"),
            ):
                hit = shared_records_v3.lookup(cache, package, before, after)
                assert hit["snapshotSchema"] == 3 and hit["status"] == "found", hit
                assert any(row["id"] == expected_id and row["evidenceScope"]["level"] == level
                           for row in hit["knowledge"]), hit
            query_check = lookup_checks.check_current_corpus_queries if current_contracts else check_stage_b_queries
            current_v3_stage_b = query_check(partial(shared_records_v3.lookup, cache), 3)

            if any(row["id"].startswith("receiving-20261210-") for row in rows):
                for reader, directory in ((shared_records_v2, scratch / "current-v2-only-client"),
                                          (shared_records_v3, cache)):
                    receiving[f"v{reader.SCHEMA}"] = lookup_checks.check_receiving_queries(
                        partial(reader.lookup, directory), reader.SCHEMA, rows)

            # A valid v3 signature still cannot authorize unscoped legacy rows.
            damaged = copy.deepcopy(enriched)
            del damaged[0]["evidenceScope"]
            # Construct the malformed wire bytes directly; the normal producer
            # correctly rejects them before it creates any edition.
            bad = copy.deepcopy(index)
            bucket = hashlib.sha256(damaged[0]["package"].encode()).hexdigest()[:2]
            descriptor = next(desc for desc in bad["buckets"][bucket]
                              if any(row["id"] == damaged[0]["id"] for row in
                                     json.loads((current / desc["path"]).read_bytes())["records"]))
            payload = json.loads((current / descriptor["path"]).read_bytes())
            for row in payload["records"]:
                if row["id"] == damaged[0]["id"]:
                    del row["evidenceScope"]
            raw_payload = canonical(payload)
            digest = hashlib.sha256(raw_payload).hexdigest()
            descriptor.update(path=f"shards/{bucket}/{digest}.json", sha256=digest, bytes=len(raw_payload))
            bad["revision"] += 1
            raw_index = canonical(bad)
            replacements = {"index.json": raw_index,
                            "index.sig": key.sign(shared_records_v3.DOMAIN + hashlib.sha256(raw_index).digest()),
                            descriptor["path"]: raw_payload}
            def corrupted(path, limit):
                return replacements[path] if path in replacements else read(path, limit)
            assert not shared_records_v3.refresh_from_mirror(cache, corrupted)
            assert shared_records_v3.lookup(cache, "react-dom", "18.2.0", "18.3.1")["status"] == "found"
        finally:
            shared_records_v2.public_key_file = original_pin
        if args.signed_freshness:
            with patch.object(shared_records_v2, "public_key_file", pin):
                legacy_hit = shared_records_v3.lookup(cache, "react-dom", "18.2.0", "18.3.1")
            assert legacy_hit["freshness"] == "NOT_TIME_BOUNDED", legacy_hit
            freshness_receipt = check_signed_freshness(corpus, ledger, trusted, retained_identity, scratch, pin, env)
            verify_legacy_reader(old_python, scratch / "time-bounded", pin, corpus_file, old_env,
                                 installed=bool(args.legacy_python), signed=True, current_corpus=current_contracts)
    print(json.dumps({"records": len(rows), "evidenceLevels": dict(Counter(
        row["evidenceScope"]["level"] for row in enriched)), "sourceSha256": result["v3"]["sourceSha256"],
        "legacyV2": "PASS", "scopedV3": "PASS", "signedMissingScope": "REJECTED",
        "v2LookupSemantics": "PASS", "equalRevisionReplacement": "REJECTED",
        "stageBLookups": {"legacyV2": "PASS", "currentV2": current_v2_stage_b,
                          "currentV3": current_v3_stage_b},
        "receivingProjectLookups": receiving,
        "registryRequests": 0, "installedRuntime": installed, "signedFreshness": freshness_receipt}, sort_keys=True))


if __name__ == "__main__":
    main()
