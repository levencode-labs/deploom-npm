"""Validate compact historical measurements and compare component decisions by position.

This offline check does not replace live verification of the signed editions.
"""
from collections import Counter
import json
from math import ceil
from pathlib import Path
import re
from statistics import median
import sys

from evaluate_receivers import HERE, MODES, SET_HASH, ORACLE_HASH, digest, load, require


def stats(values):
    return {"median": median(values), "p95": sorted(values)[ceil(len(values)*.95)-1],
            "max": max(values), "total": sum(values)}


def check(path, cases):
    receipt = json.loads(path.read_bytes())
    reader, edition, transport = (receipt[k] for k in ("reader","edition","stdio"))
    samples = receipt["samples"]
    require(reader["status"]=="EXACT_PUBLISHED_WHEEL_INSTALLED" and
            reader["mcpVersion"]==receipt["runtime"]["deploomMcp"]=="0.2.38" and
            reader["wheelSha256"]=="6b573b1d67560ed47f593acd5d17b0f382058f64302c427ec06a5469571d0383",
            "wrong runtime")
    require(receipt["inputs"]==dict(holdout=SET_HASH,oracle=ORACLE_HASH,
                runner=digest((HERE/"evaluate_receivers.py").read_bytes()),
                rubric=digest((HERE/"RUBRIC.md").read_bytes())), "cohort or grader drift")
    require(len(samples)==transport["equal"]==transport["cases"]==75 and
            transport["queries"]==sum(receipt["coverageAxis"].values())==285 and
            transport["cohort"]==SET_HASH and transport["indexSha256"]==edition["indexSha256"] and
            transport["recordMatches"] and transport["installedRecordSha256"]==receipt["runtime"]["distRecordSha256"]
            and transport["transport"]=="stdio" and edition["schema"]==4 and
            edition["window"]["freshness"]=="FRESH", "incomplete transport or edition")
    if edition["trust"]=="installed-publisher-key":
        require(edition["revision"]==111 and edition["indexSha256"]==
                "32b4e1001c7daff328aaa29ed8ed07c3344fdf2a93634188efe836fcb786c21b","unexpected baseline")
    else:
        require(transport["publisherVerified"] is False and
                edition["trust"]==transport["trust"]=="isolated-test-key" and
                transport["publicKeySha256"]==edition["publicKeySha256"],"unmarked test edition")
    for item, case in zip(samples,cases,strict=True):
        require(item["id"]==case["id"] and item["profile"]==case["profile"] and
                len(item["decisions"])==len(case["changes"]) and set(item["decisions"]) <= {"0","1"} and
                re.fullmatch("[a-f0-9]{64}",item["sha256"]) and
                all(type(item[k]) is int and item[k]>0 for k in ("ns","textBytes")), "invalid row")
    require(not receipt["summary"]["errors"],"unresolved contradictions")
    for mode in ("all",*MODES):
        rows=[r for r in samples if mode=="all" or r["profile"]==mode]
        require(receipt["profiles"][mode]=={k:stats([r[k] for r in rows]) for k in ("ns","textBytes")},
                "timing or size drift")
        summary=receipt["summary"]["overall" if mode=="all" else mode]
        require(len(rows)==summary["trusted"]==summary["total"]==(75 if mode=="all" else 15) and
                sum("1" in x["decisions"] for x in rows)==summary["useful"] and
                sum("0" not in x["decisions"] for x in rows)==summary["allComponents"], "score mismatch")
    require(sum(x["decisions"].count("1") for x in samples)==sum(receipt["summary"]["decisions"].values()),
            "component count drift")
    return receipt


def delta(a,b):
    counts=Counter(zip(a,b,strict=True))
    return {"added":counts[(False,True)],"lost":counts[(True,False)]}


def compare(base, other):
    require(base["runtime"]==other["runtime"] and base["reader"]==other["reader"],"reader drift")
    x,y=[[i["decisions"] for i in r["samples"]] for r in (base,other)]
    return {"useful":delta(*[["1" in s for s in xs] for xs in (x,y)]),
            "complete":delta(*[["0" not in s for s in xs] for xs in (x,y)]),
            "components":delta(*[[k=="1" for k in "".join(xs)] for xs in (x,y)])}


if __name__=="__main__":
    if len(sys.argv)<2:
        raise SystemExit("Pass the historical baseline receipt followed by comparison receipts.")
    cohort=load("holdout.jsonl",SET_HASH)
    baseline=check(Path(sys.argv[1]),cohort)
    require(baseline["edition"]["trust"]=="installed-publisher-key","base must use publisher pin")
    print(sys.argv[1],baseline["summary"]["overall"])
    for source in sys.argv[2:]:
        arm=check(Path(source),cohort)
        print(source,arm["summary"]["overall"],compare(baseline,arm))
