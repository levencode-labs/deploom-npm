"""Produce a separate typed edition from the verified v3 corpus and reviewed bindings."""
import argparse
from pathlib import Path

from deploom_mcp.knowledge_contract_v2 import MAX_CORPUS_BYTES, validate_corpus
from deploom_mcp.knowledge_contract_v3 import validate_record
from evidence_scopes import annotate_corpus, canonical, record_digest, _parse
from shards_v2 import write_shards


def validate_typed_corpus(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_CORPUS_BYTES:
        raise ValueError("Typed corpus size")
    data = _parse(raw)
    if (not isinstance(data, dict) or set(data) != {"schema", "records"}
            or type(data["schema"]) is not int or data["schema"] != 3 or not isinstance(data["records"], list)):
        raise ValueError("Typed corpus envelope")
    original = []
    for row in data["records"]:
        validate_record(row)
        old = {k: v for k, v in row.items() if k != "applicability"}
        original.append({**old, "schema": 2})
    # Retain the existing duplicate/content/count checks even if predicates differ.
    validate_corpus(canonical({"schema": 2, "records": original}))
    return data


def typed_from_reviewed(scoped, ledger_raw):
    data = validate_corpus(scoped)
    ledger = _parse(ledger_raw)
    if (not isinstance(ledger, dict) or set(ledger) != {"schema", "bindings"}
            or type(ledger["schema"]) is not int or ledger["schema"] != 1
            or not isinstance(ledger["bindings"], list) or not 1 <= len(ledger["bindings"]) <= len(data["records"])):
        raise ValueError("Invalid predicate ledger")
    by_id = {row["id"]: row for row in data["records"]}
    seen = set()
    for entry in ledger["bindings"]:
        if (not isinstance(entry, dict) or set(entry) != {"id", "scopedRecordSha256", "applicability"}
                or not isinstance(entry["id"], str) or entry["id"] not in by_id or entry["id"] in seen):
            raise ValueError("Duplicate or unreviewed predicate binding")
        row = by_id[entry["id"]]
        if record_digest(row) != entry["scopedRecordSha256"]:
            raise ValueError("Predicate binding differs from reviewed scoped record")
        row["applicability"] = entry["applicability"]
        seen.add(row["id"])
    for row in data["records"]:
        row["schema"] = 3
    encoded = canonical({"schema": 3, "records": data["records"]})
    validate_typed_corpus(encoded)
    return encoded


def build(corpus, scopes, ledger, destination, *, revision, trusted_commit):
    scoped = annotate_corpus(corpus, scopes, trusted_commit=trusted_commit)
    raw = typed_from_reviewed(scoped, ledger)
    return write_shards(raw, Path(destination) / "v4", revision=revision,
                        trusted_commit=trusted_commit, edition_schema=4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("corpus", "scopes", "ledger", "destination"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--revision", type=int, required=True)
    parser.add_argument("--trusted-commit", required=True)
    args = parser.parse_args()
    result = build(args.corpus.read_bytes(), args.scopes.read_bytes(), args.ledger.read_bytes(),
                   args.destination, revision=args.revision, trusted_commit=args.trusted_commit)
    print(result["sourceSha256"], result["recordCount"])
