"""Recheck one released-reader arm with frozen grading and separate stdio timing."""
import argparse
import asyncio
from collections import Counter
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

import check_receipts
import evaluate_receivers as grade
import verify_stdio as transport
from evaluate_receivers import HERE, digest, require


def read(root, name):
    return json.loads((root / name).read_bytes())


def stats(values):
    return {"median": median(values), "p95": sorted(values)[ceil(len(values)*.95)-1],
            "max": max(values), "total": sum(values)}


def validate():
    require(digest((HERE / "acceptance.sha256").read_bytes()) ==
            "a2528a17b293eb690a50fd5c4bd135525f7bde4717b6d9458e6a5de68692b1a5", "rubric changed")
    for line in (HERE / "acceptance.sha256").read_text().splitlines():
        sha, name = line.split("  ")
        require(digest((HERE / name).read_bytes()) == sha, "changed input")
    require(digest((HERE / "verify_stdio.py").read_bytes()) ==
            "3b0353664d7b179e8dedb21298a7d385e464c6a01e2b5b8b30c0bd5cc24e38e1", "transport changed")
    train = grade.load("training.jsonl", "037131002e3dc6b6bf1ac1d308257675c7922a386b2b905dc2826cffe8dc15bb")
    cohort = grade.load("holdout.jsonl", grade.SET_HASH)
    for key in ("project", "head"):
        require({c[key].lower() for c in cohort}.isdisjoint(c[key].lower() for c in train), "training overlap")
    return cohort


async def measure(args):
    cohort = validate()
    sys.path.insert(0, str(args.ci.resolve()))
    from installed_release_guard import check_installed
    reader = check_installed(args.ci/"mcp-release.json")
    require(reader["wheelSha256"] == "6b573b1d67560ed47f593acd5d17b0f382058f64302c427ec06a5469571d0383",
            "expected released MCP 0.2.38")
    arm = args.arm
    report = read(arm, "results.json")
    oracle = {r["id"]: {x["name"]: x for x in r["checks"]}
              for r in grade.load("independent/checked.jsonl",grade.ORACLE_HASH)}
    check_receipts.check(arm, cohort, oracle)
    samples = []

    class Measured(transport.ClientSession):
        async def call_tool(self, *positional, **keywords):
            start = perf_counter_ns()
            response = await super().call_tool(*positional, **keywords)
            elapsed = perf_counter_ns() - start
            samples.append((elapsed, len(response.content[0].text.encode("utf-8"))))
            return response

    # Only measure the ordinary call. Keep the signed importer, grader,
    # requests, response equality checks and child server unchanged.
    with patch.object(transport, "ClientSession", Measured), TemporaryDirectory() as scratch:
        await transport.execute(args, Path(scratch).resolve())
    wire = read(arm, "stdio.json")
    require(wire["recordMatches"] and wire["equal"] == len(samples) == 75, "wheel or stdio mismatch")
    records = [json.loads(line) for line in (arm / "responses.jsonl").read_bytes().splitlines()]
    exact, axes, all_rows = Counter(), Counter(), []
    for case, scored, recorded, observation, pair in zip(cohort,report["cases"],records,wire["observed"],samples,strict=True):
        require(case["id"] == scored["id"] == recorded["id"] == observation["id"], "case drift")
        axes.update(c["coverageAxis"] for c in scored["components"])
        for row in recorded["response"]["results"]:
            exact.update(card["applicability"]["status"] for card in row["knowledge"]
                         if card["matchStrength"] == "verified-exact-transition")
        all_rows.append({"id":case["id"], "profile":case["profile"], "sha256":observation["digest"],
                         "decisions":"".join("1" if c["decision"] else "0" for c in scored["components"]),
                         "ns":pair[0], "textBytes":pair[1]})
    receipt = {"scope":"PUBLIC_STATIC_LOCK_DIAGNOSTICS", "reader":reader, "runtime":report["runtime"],
               "inputs":report["inputs"], "edition":report["edition"], "summary":report["summary"],
               "exactCards":exact, "coverageAxis":axes, "stdio":{k:v for k,v in wire.items() if k!="observed"},
               "profiles":{}, "samples":all_rows}
    for mode in ("all",*grade.MODES):
        rows = [r for r in all_rows if mode=="all" or r["profile"]==mode]
        receipt["profiles"][mode] = {k:stats([r[k] for r in rows]) for k in ("ns","textBytes")}
    with args.output.open("x",encoding="utf-8",newline="\n") as output:
        output.write(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print(receipt["profiles"]["all"], receipt["summary"]["overall"], dict(exact))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ci",type=Path,required=True,help="Path to the released CLI source ci/ directory")
    parser.add_argument("--site",type=Path,required=True)
    parser.add_argument("--arm",type=Path,required=True,help="Output of the unchanged evaluate_receivers.py")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--test-key",type=Path,help="Only for a separate test-signed edition")
    asyncio.run(measure(parser.parse_args()))
