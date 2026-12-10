"""Qualify actual signed freshness with the accepted installed data reader."""
import argparse
from collections import Counter
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from installed_knowledge_candidate import check_installed_candidate
from check_legacy_knowledge import check_stage_b_queries, check_current_corpus_queries, uses_current_contracts, check_receiving_queries

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cache"))
from evidence_scopes import annotate_corpus
from freshness_readback import publication_identity


def verify(site, revision, legacy_python, candidate_wheel):
    identity = check_installed_candidate(candidate_wheel)
    from deploom_mcp import shared_records, shared_records_v2, shared_records_v3
    source = ROOT / "knowledge/v2/records.json"
    raw = source.read_bytes()
    current_contracts = uses_current_contracts(json.loads(raw)["records"])
    trusted = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    annotated = annotate_corpus(raw, (ROOT / "knowledge/v3/evidence-scopes.json").read_bytes(), trusted_commit=trusted)
    legacy = shared_records.verified((site / "v1/cache.json").read_bytes(), (site / "v1/cache.sig").read_bytes())
    if legacy["revision"] != revision:
        raise ValueError("SIGNED_CANDIDATE_REVISION_MISMATCH")
    editions = {}
    with tempfile.TemporaryDirectory() as temporary, patch("socket.getaddrinfo", side_effect=AssertionError("Candidate verification is offline")):
        cache = Path(temporary)
        for reader, corpus in ((shared_records_v2, raw), (shared_records_v3, annotated)):
            directory = site / f"v{reader.SCHEMA}"
            def read(name, limit):
                target = (directory / name).resolve()
                if not target.is_relative_to(directory.resolve()):
                    raise ValueError("SIGNED_CANDIDATE_PATH_INVALID")
                with target.open("rb") as stream:
                    data = stream.read(limit + 1)
                if len(data) > limit:
                    raise ValueError("SIGNED_CANDIDATE_SIZE_INVALID")
                return data
            index_raw, sig = read("index.json", 2_000_000), read("index.sig", 64)
            index = reader.verified_index(index_raw, sig)
            if index["revision"] != revision or index["sourceSha256"] != hashlib.sha256(corpus).hexdigest():
                raise ValueError("SIGNED_CANDIDATE_SOURCE_MISMATCH")
            statement_raw, statement_sig = read("freshness.json", 1024), read("freshness.sig", 64)
            statement = reader.verified_freshness(statement_raw, statement_sig, index_raw, index)
            publication = publication_identity(index_raw, statement_raw, statement_sig, statement)
            rows = []
            for bucket, descriptors in index["buckets"].items():
                for descriptor in descriptors:
                    rows.extend(reader.verified_shard(read(descriptor["path"], descriptor["bytes"]), descriptor, bucket))
            expected = json.loads(corpus)["records"]
            if index["recordCount"] != len(expected) or sorted(rows, key=lambda row: row["id"]) != sorted(expected, key=lambda row: row["id"]):
                raise ValueError("SIGNED_CANDIDATE_RECORD_PARITY_FAILED")
            if not reader.refresh_from_mirror(cache, read):
                raise ValueError("INSTALLED_READER_REJECTED_SIGNED_CANDIDATE")
            query_check = check_current_corpus_queries if current_contracts else check_stage_b_queries
            cases = query_check(partial(reader.lookup, cache), reader.SCHEMA)
            receiving = check_receiving_queries(partial(reader.lookup, cache), reader.SCHEMA, rows)
            time_fields = {key: statement[key] for key in ("issuedAt", "expiresAt")}
            for instant, expected_status in ((statement["issuedAt"] - 1, "NOT_YET_VALID"),
                                             (statement["issuedAt"], "FRESH"),
                                             (statement["expiresAt"] - 1, "FRESH"),
                                             (statement["expiresAt"], "EXPIRED")):
                with patch("time.time", return_value=instant):
                    hit = reader.lookup(cache, "react-dom", "18.2.0", "18.3.1")
                if (not hit or hit.get("freshness") != expected_status
                        or any(hit.get(key) != value for key, value in time_fields.items())
                        or (hit["status"] == "found") != (expected_status == "FRESH")):
                    raise ValueError("SIGNED_CANDIDATE_FRESHNESS_BOUNDARY_FAILED")
            for damaged_raw, damaged_sig in ((index_raw + b" ", sig), (index_raw, bytes(64))):
                try:
                    reader.verified_index(damaged_raw, damaged_sig)
                except shared_records_v2.ERRORS:
                    pass
                else:
                    raise ValueError("SIGNED_CANDIDATE_TAMPER_ACCEPTED")
            other = shared_records_v3 if reader.SCHEMA == 2 else shared_records_v2
            try:
                other.verified_index(index_raw, sig)
            except shared_records_v2.ERRORS:
                pass
            else:
                raise ValueError("SIGNED_CANDIDATE_WRONG_SIGNATURE_DOMAIN_ACCEPTED")
            editions[f"v{reader.SCHEMA}"] = {
                "revision": revision, "records": len(rows), "sourceSha256": index["sourceSha256"],
                "signatureVerified": True, "stageBLookups": cases, "receivingProjectLookups": receiving, "tamperRejected": True,
                "wrongDomainRejected": True, "freshnessBoundariesVerified": True, **publication,
            }
        if any(editions["v2"][key] != editions["v3"][key] for key in ("issuedAt", "expiresAt")):
            raise ValueError("SIGNED_CANDIDATE_FRESHNESS_WINDOWS_DIFFER")
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    result = subprocess.run([str(legacy_python.absolute()), str(ROOT / "ci/check_legacy_knowledge.py"),
                             str(site), str(ROOT / "cache/records-public.hex"), str(source),
                             "--signed-candidate", "--installed", *(["--current-corpus"] if current_contracts else [])], env=environment, check=True,
                            capture_output=True, text=True, timeout=60)
    legacy_report = json.loads(result.stdout)
    return {"schema": 1, "runtime": identity, "state": "SIGNED_CANDIDATE_NOT_YET_DEPLOYED", "sourceCommit": trusted,
            "v1": {"revision": revision, "signatureVerified": True}, "knowledge": editions,
            "legacyV2": legacy_report, "publicNetworkRequests": 0,
            "evidenceLevels": dict(sorted(Counter(row["evidenceScope"]["level"] for row in json.loads(annotated)["records"]).items()))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--revision", type=int, required=True)
    parser.add_argument("--legacy-python", type=Path, required=True)
    parser.add_argument("--candidate-wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = verify(args.site.resolve(), args.revision, args.legacy_python, args.candidate_wheel)
    args.output.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, sort_keys=True))
