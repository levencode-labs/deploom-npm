"""Offline consistency checks of recorded measurement files. Does not qualify freshness."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from evaluate_receivers import HERE, MODES, SET_HASH, ORACLE_HASH, digest, load, require, summary


def check(path, cases, oracle):
    report = json.loads((path / "results.json").read_bytes())
    require(report["inputs"] == {"holdout": SET_HASH, "oracle": ORACLE_HASH,
                                 "runner": digest((HERE / "evaluate_receivers.py").read_bytes()),
                                 "rubric": digest((HERE / "RUBRIC.md").read_bytes())}, "wrong test inputs")
    wire = (path / "responses.jsonl").read_bytes()
    require(digest(wire) == report["responsesSha256"], "wire mismatch")
    records = [json.loads(line) for line in wire.splitlines()]
    index = report["edition"]
    require(index["schema"] == 4 and index["window"]["freshness"] == "FRESH", "missing original freshness")
    verified, qualifying, misses = 0, Counter(), Counter()
    for case, record, grade in zip(cases, records, report["cases"], strict=True):
        cid, profile = case["id"], case["profile"]
        require(cid == grade["id"] == record["id"] and grade["profile"] == profile, "scenario reordered")
        body = record["response"]
        require(grade["trusted"] and body["snapshotSha256"] == index["indexSha256"]
                and body["snapshotRevision"] == index["revision"] and body["sourceSha256"] == index["sourceSha256"]
                and body["freshness"] == "FRESH" and body["authority"] == "ADVISORY_ONLY", "wrong edition")
        decisions = []
        for package, item, score in zip(case["changes"], body["results"], grade["components"], strict=True):
            old, new = case["changes"][package]
            require(package == item["package"] == score["name"] and item["from_version"] == old
                    and item["to_version"] == new and item["package_manager"] == profile.split("-")[0], "wrong query")
            expected = oracle[cid][package]
            require(old == expected["from"] and new == expected["to"] and expected["baseAcceptsSource"] is True
                    and expected["headAcceptsTarget"] is True, "oracle mismatch")
            verified += 1
            d = item.get("diagnostic", {})
            if not grade["useful"]:
                misses[score["coverageAxis"]] += 1
            if not score["decision"]:
                continue
            require(not score["errors"], "contradictory component")
            require(body["projectObservation"]["managerMode"] == MODES[profile], "unconfirmed mode")
            if score["decision"] == "required-declaration-edit":
                require(d["targetInDeclaredRange"] is False and expected["baseAcceptsTarget"] is False
                        and expected["baseSpec"] != expected["headSpec"], "unconfirmed edit")
            elif score["decision"] == "compatible-declaration-observed-lock":
                require(d["observedVersion"] == old and d["targetInDeclaredRange"] is True
                        and expected["baseAcceptsTarget"] is True, "unconfirmed range")
            elif score["decision"] == "exact-confirmed-action":
                require(any(c["applicability"]["status"] == "APPLICABLE"
                            and c["matchStrength"] == "verified-exact-transition" for c in item["knowledge"]),
                        "unconfirmed exact action")
            else:
                raise ValueError("unknown decision")
            decisions.append(score["decision"])
        clean = not any(row["errors"] for row in grade["components"])
        require(grade["useful"] == (clean and bool(decisions)), "wrong case grade")
        require(grade["allComponents"] == (clean and len(decisions) == len(case["changes"])), "wrong completeness")
        if grade["useful"]:
            qualifying.update(decisions)
    require(report["summary"] == summary(report["cases"]), "wrong rollup")
    require(report["summary"]["decisions"] == qualifying and report["summary"]["missedCaseAxes"] == misses,
            "wrong component tally")
    print(path.name, index["trust"], index["revision"], "verified queries", verified,
          "useful", report["summary"]["overall"]["useful"], "/", len(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=Path)
    parser.add_argument("--training", type=Path)
    args = parser.parse_args()
    frozen = load("holdout.jsonl", SET_HASH)
    independent = {r["id"]: {v["name"]: v for v in r["checks"]}
                   for r in load("independent/checked.jsonl", ORACLE_HASH)}
    require(len({r["head"] for r in frozen}) == len(frozen) == 75, "repeated upstream head")
    require(Counter(r["profile"] for r in frozen) == Counter({mode: 15 for mode in MODES}), "profile imbalance")
    if args.training:
        training = args.training.read_bytes()
        require(sha256(training).hexdigest()=="037131002e3dc6b6bf1ac1d308257675c7922a386b2b905dc2826cffe8dc15bb",
                "training snapshot changed")
        train = [json.loads(x) for x in training.splitlines()]
        for key in ("project", "head"):
            require(not {r[key].lower() for r in frozen}.intersection(r[key].lower() for r in train),
                    "training overlap: " + key)
        print("Training disjoint", len(train), len(frozen))
    for run in args.runs:
        check(run, frozen, independent)
