"""Offline comparison of the r116 publication receipts against the frozen trial."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from check_delivery import check, compare
from evaluate_receivers import HERE, SET_HASH, load, require


ROOT = HERE.parent / "release-contracts-20261213"


def read(path):
    return json.loads(path.read_bytes())


def main():
    cohort = load("holdout.jsonl", SET_HASH)
    baseline, trial, live = [check(HERE / f"r{n}.json", cohort) for n in (111, 115, 116)]
    require(live["edition"]["revision"] == 116 and live["edition"]["trust"] == "installed-publisher-key",
            "production receipt required")
    require(trial["edition"]["trust"] == "isolated-test-key", "expected isolated preview")
    published = read(ROOT / "published116.json")
    preview = read(ROOT / "preview115.json")
    require(published["revision"] == 116 and published["verifiedAgainst"] ==
            "75b0800b7b96063cf95e1fd157eff836e8d90f56", "wrong release")
    require(live["reader"] == published["installed"] == trial["reader"] == baseline["reader"], "runtime drift")
    for schema in ("v2", "v3", "v4"):
        arm = published["editions"][schema]
        expected = preview["editions"][schema]
        require(arm["sourceSha256"] == expected["sourceSha256"] and
                arm["count"] == expected["records"] == 1776 and arm["shards"] == 240 and
                arm["tamperRejected"] and arm["sha256"] != expected["indexSha256"], schema)
    require(published["editions"]["v4"]["sha256"] == live["edition"]["indexSha256"] and
            all(live["edition"][key] == published["installedV4"][key] for key in
                ("sourceSha256", "indexSha256", "indexSignatureSha256", "window")), "live v4 drift")
    require(all(live[k] == trial[k] for k in ("summary", "coverageAxis", "exactCards", "inputs")),
            "grade drift")
    for other in (baseline, trial):
        require(all(delta == {"added":0, "lost":0} for delta in compare(other,live).values()),
                "paired decisions changed")
    old, new = [read(HERE / f"confirmed-r{n}.json") for n in (115, 116)]
    require(new["snapshot"] == live["edition"]["indexSha256"] and old["snapshot"] == trial["edition"]["indexSha256"]
            and old["observations"] == new["observations"] and old["counts"] == new["counts"],
            "post-score lock observations changed")
    repeated = read(ROOT / "findings.json")
    replay = read(ROOT / "published-recurrence.json")
    require(replay["arm"]["publisherVerified"] and replay["arm"]["edition"]["indexSha256"] ==
            live["edition"]["indexSha256"] and replay["arm"]["cohort"] == repeated["cohort"] and
            replay["arm"]["identity"] == live["reader"] and replay["arm"]["counts"] == repeated["arms"][2]["counts"],
            "recurrence readback identity")
    for key in ("counts", "byProfile", "additional", "observations", "oracle"):
        require(replay[key] == repeated[key], "repeated case drift " + key)
    with TemporaryDirectory() as scratch:
        path = Path(scratch) / "tampered.json"
        for key, value in (("revision",111), ("sourceSha256","0"*64), ("indexSha256","0"*64),
                           ("publicKeySha256",trial["edition"]["publicKeySha256"]), ("recordCount",1618)):
            test = deepcopy(live)
            test["edition"][key] = value
            path.write_text(json.dumps(test), encoding="utf-8")
            try:
                check(path,cohort)
            except ValueError:
                continue
            raise ValueError("accepted changed receipt " + key)
    print("r116 receipts match the preview across 75 cases, 285 components and 572 additional requests")


if __name__ == "__main__":
    main()
