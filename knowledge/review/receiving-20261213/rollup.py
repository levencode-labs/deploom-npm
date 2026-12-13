"""Compare frozen training lookups and public receipts. No network, no project execution."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FILES = ("v2/records.json", "v3/evidence-scopes.json", "v4/predicates.json", "coverage-inputs.json")


def require(condition, error):
    if not condition:
        raise ValueError(error)


def get(path):
    return json.loads((HERE / path).read_bytes())


def digest(path):
    return sha256((HERE / path).read_bytes()).hexdigest()


def group(label):
    return {"react": "react-routing", "routing": "react-routing",
            "build": "build-pwa", "pwa": "build-pwa"}.get(label, label)


def measures(rows, bindings, training):
    pairs = defaultdict(set)
    for record in rows:
        for edge in record["verifiedTransitions"]:
            pairs[record["package"],edge["from"],edge["to"]].update(record["packageManagers"])
    kinds = Counter()
    for _, a, b in pairs:
        x,y = a.split("."), b.split(".")
        kinds["major" if x[0] != y[0] else "minor" if x[1] != y[1] else "patch"] += 1
    support = Counter(mode for item in bindings for rule in item["applicability"]["predicates"]
                      if rule["kind"] == "PACKAGE_MANAGER" for mode in rule.get("modes", ()))
    counts, missing = defaultdict(Counter), defaultdict(Counter)
    packages = {name for name,_,_ in pairs}
    for case in training:
        for name, label in case["directions"].items():
            edge = (name, *case["changes"][name])
            axis = ("package" if name not in packages else "transition" if edge not in pairs
                    else "manager" if case["profile"].split("-")[0] not in pairs[edge] else "exactManagerFamily")
            counts[group(label)][axis] += 1
            if axis != "exactManagerFamily":
                missing[group(label)][name] += 1
    return dict(records=len(rows), exact=len(pairs), transitionTypes=kinds, typed=len(bindings),
                explicitProfilePredicates=support, trainingByArea=counts,
                largestRemainingTrainingGaps={k:v.most_common(5) for k,v in missing.items()})


def main(candidate):
    training = [json.loads(r) for r in (HERE/"training.jsonl").read_bytes().splitlines()]
    baseline = ROOT/"knowledge"
    base = get(baseline/FILES[0])["records"]
    new = get(candidate/FILES[0])["records"]
    oldrules = get(baseline/FILES[2])["bindings"]
    rules = get(candidate/FILES[2])["bindings"]
    require(len(base)==1551 and len(new)==1614 and new[:len(base)]==base, "changed original records")
    require(rules[:len(oldrules)]==oldrules, "changed original predicates")
    ids = {r["id"] for r in new[len(base):]}
    require(len(ids)==63 and ids=={r["id"] for r in rules[len(oldrules):]}, "missing predicate")
    by_package = {}
    for case in training:
        for name, area in case["directions"].items():
            require(by_package.setdefault(name,group(area))==group(area),"ambiguous area")
    additions = Counter(by_package[r["package"]] for r in new[len(base):])
    require(len(additions)==8, "missing area")
    preview = get("proposal/preview.json")
    require(digest(candidate/FILES[0])==preview["editions"]["v2"]["sourceSha256"],"source drift")
    arms = {name:get(name+"/results.json") for name in ("before","final-r111","final-candidate")}
    for key, report in arms.items():
        expected = (preview["installedV4"] if key=="final-candidate" else get("r111-installed.json")["edition"])
        for field in ("sourceSha256","indexSha256","revision"):
            require(report["edition"][field]==expected[field],"wrong arm edition")
    require(arms["final-r111"]["runtime"]==arms["final-candidate"]["runtime"],"reader drift")
    out = dict(scope="PUBLIC_REVIEW_ONLY", proof="Exact manager family is retrieval only. Check mode, versions and applicability separately.",
               source=preview["source"], readerCommit="aad655dd0c114e062d15a654ad23060c45d5a548",
               readerSha256=get("controls/wheel4-check.json")["sha256"],
               promotionSha256=digest("proposal/promotion.patch"),
               candidateFiles={p:digest(candidate/p) for p in FILES},
               baseline=measures(base,oldrules,training), proposed=measures(new,rules,training),
               recordsAdded=additions, installed={key:r["summary"] for key,r in arms.items()})
    print(json.dumps(out,indent=2,sort_keys=True))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve()/"knowledge")
