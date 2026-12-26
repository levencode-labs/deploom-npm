"""Read-only, offline, T0 queue. No client records, signing or package execution."""
import argparse
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from semantic_version import NpmSpec, Version

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from candidate_inputs import PACKAGES, HASH, VERSION, InvalidInput, canonical, digest, load, parse, read, require

EXTRACTOR = "npm-contract/1"
NAME = re.compile(r"(?:@[a-z0-9._-]+/)?[a-z0-9][a-z0-9._-]*")
ALLOWED = {"PENDING", "HOLD", "REJECT", "KEEP_FOR_TESTS"}


def contract(fields):
    result = {}
    meta = fields.get("peerDependenciesMeta", {})
    require(isinstance(meta, dict) and len(meta) <= 128, "UNKNOWN_METADATA")
    for key, settings in meta.items():
        require(len(key) <= 128 and NAME.fullmatch(key) and isinstance(settings, dict)
                and set(settings) <= {"optional"} and type(settings.get("optional", False)) is bool,
                "UNKNOWN_OPTIONAL")
    for section, kind in (("engines", "engine"), ("peerDependencies", "peer")):
        values = fields.get(section, {})
        require(isinstance(values, dict) and len(values) <= 128, "UNKNOWN_METADATA")
        for key, spec in values.items():
            require(len(key) <= 128 and NAME.fullmatch(key) and isinstance(spec, str)
                    and 0 < len(spec) <= 160 and spec.strip() and re.fullmatch(r"[0-9.xX*~^=<>| -]+", spec)
                    and not re.search(r"[0-9]{10}", spec),
                    "UNKNOWN_RANGE")
            NpmSpec(spec)
            item = {"range": spec}
            if kind == "peer":
                item["optional"] = meta.get(key, {}).get("optional", False)
            result[f"{kind}:{key}"] = item
    return result


def compare(before, after):
    if before is None or after is None:
        return ("ADDED" if before is None else "REMOVED"), None
    if before.get("optional") != after.get("optional"):
        return "OPTIONALITY_CHANGED", None
    old, new = NpmSpec(before["range"]), NpmSpec(after["range"])
    if old == new:
        return "EQUIVALENT", None
    # A concrete stable version is a witness. Agreement on probes is not proof.
    probes = {(0, 0, 0)}
    for expr in (before["range"], after["range"]):
        for match in re.findall(r"[0-9]+(?:\.[0-9]+){0,2}", expr):
            parts = list(map(int, match.split(".")))
            major, minor, patch = (parts + [0, 0])[:3]
            probes.update(((major, minor, patch), (major, minor, patch + 1),
                           (major, minor + 1, 0), (major + 1, 0, 0)))
    for point in sorted(probes):
        version = Version(major=point[0], minor=point[1], patch=point[2])
        if old.match(version) != new.match(version):
            return "RANGE_CHANGED", {"version": str(version), "before": old.match(version), "after": new.match(version)}
    return "UNKNOWN_EQUIVALENCE", None


def inspect_pair(name, left, right, ledger, source):
    pair = {"package": name, "from": left["version"], "to": right["version"], "profile": "npm"}
    evidence = [{k: row[k] for k in ("manifestSha256", "sri", "published")} for row in (left, right)]
    bindings = {name + "@" + row["version"]: digest([row["manifestSha256"], row["sri"], row["fields"]])
                for row in (left, right)}
    require(all(ledger["sources"].get(k, v) == v for k, v in bindings.items()), "SOURCE_CONFLICT")
    old, new = contract(left["fields"]), contract(right["fields"])
    changes, pending = [], {}
    for subject in sorted(old.keys() | new.keys()):
        a, b = old.get(subject), new.get(subject)
        if a == b:
            continue
        category, witness = compare(a, b)
        identity = {**pair, "subject": subject, "kind": "manifest-requirement"}
        key = digest(identity)
        fact = {**identity, "before": a, "after": b, "classification": category,
                "witness": witness, "extractor": EXTRACTOR, "evidence": evidence, "source": source}
        candidate_id = digest(fact)
        previous = ledger["facts"].get(key)
        require(not previous or previous["id"] == candidate_id, "CLAIM_CONFLICT")
        if category == "EQUIVALENT":
            stage = "SKIP_EQUIVALENT"
        elif category == "UNKNOWN_EQUIVALENCE":
            stage = "QUARANTINE"
        elif previous:
            stage = "SEEN"
        else:
            stage = "DRAFT"
        if stage == "DRAFT":
            pending[key] = {"id": candidate_id, "decision": "PENDING"}
        changes.append({**fact, "key": key, "id": candidate_id, "stage": stage,
                        "decision": previous["decision"] if previous else None})
    reversed_dates = datetime.fromisoformat(left["published"]) > datetime.fromisoformat(right["published"])
    return {**pair, "datesReversed": reversed_dates,
            "behavior": "REVIEW_REQUIRED", "changes": changes}, bindings, pending


def check_ledger(ledger):
    require(set(ledger) == {"sources", "facts"} and isinstance(ledger["sources"], dict)
            and isinstance(ledger["facts"], dict), "INVALID_LEDGER")
    for key, value in ledger["sources"].items():
        name, _, version = key.partition("@")
        require(name in PACKAGES and VERSION.fullmatch(version) and HASH.fullmatch(value), "INVALID_BINDING")
    for key, value in ledger["facts"].items():
        require(HASH.fullmatch(key) and set(value) == {"id", "decision"}
                and HASH.fullmatch(value["id"]) and value["decision"] in ALLOWED, "INVALID_DECISION")


def report(pairs, errors, ledger, source):
    check_ledger(ledger)
    require(not pairs.keys() & errors.keys() and pairs.keys() | errors.keys() == set(PACKAGES), "INVALID_COVERAGE")
    next_ledger = {key: dict(rows) for key, rows in ledger.items()}
    rejected, results = dict(errors), []
    for name in sorted(pairs):
        try:
            row, bindings, pending = inspect_pair(name, *pairs[name], ledger, source)
        except (ValueError, KeyError, TypeError, OverflowError) as err:
            rejected[name] = str(err) if isinstance(err, InvalidInput) else "INVALID_CONTRACT"
            continue
        results.append(row)
        next_ledger["sources"].update(bindings)
        next_ledger["facts"].update(pending)
    changes = [fact for row in results for fact in row["changes"]]
    drafts = [fact for fact in changes if fact["stage"] == "DRAFT"]
    waiting = [f for f in changes if f["stage"] == "DRAFT" or f["decision"] == "PENDING"]
    # One fact per package before a second fact from the same package.
    first = {}
    for fact in waiting:
        first.setdefault(fact["package"], fact["id"])
    order = list(dict.fromkeys([*first.values(), *(f["id"] for f in waiting)]))
    queue = order[:5]
    return {"schema": 1, "authority": "REVIEW_ONLY", "source": source, "extractor": EXTRACTOR,
            "projectBuild": "NOT_RUN", "pairs": results, "quarantine": rejected,
            "textDeltas": len(changes), "draftCount": len(drafts), "reviewThisRun": queue,
            "backlog": order[5:],
            "estimatedReviewMinutes": [30 + 10 * len(queue), 30 + 20 * len(queue)],
            "missingPriorFacts": sorted(ledger["facts"].keys() - {f["key"] for f in changes}),
            "proposedLedger": next_ledger}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--ledger", type=Path, default=Path(__file__).with_name("candidate_review.json"))
    args = parser.parse_args()
    try:
        pairs, errors = load(args.input, int(time.time()))
        output = report(pairs, errors, parse(read(args.ledger, 2_000_000)), "OFFLINE_SRI_RECHECK")
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        sys.exit("Invalid or stale source bundle or review ledger. No candidates issued.")
    sys.stdout.buffer.write(canonical(output) + b"\n")


if __name__ == "__main__":
    main()
