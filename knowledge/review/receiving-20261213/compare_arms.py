"""Side-by-side reader and edition comparisons. No holdout details for tuning."""
import json
import sys
from collections import Counter
from pathlib import Path
from evaluate_receivers import SET_HASH, load

cases = load("holdout.jsonl", SET_HASH)
previous = None
for source in sys.argv[1:]:
    path = Path(source)
    report = json.loads((path/"results.json").read_bytes())
    items = [json.loads(row) for row in (path/"responses.jsonl").read_bytes().splitlines()]
    outcomes = {}
    coverage = Counter()
    shown = Counter()
    exact_queries = exact_cases = any_applicable = 0
    for case, item, grades in zip(cases, items, report["cases"], strict=True):
        if not case["id"] == item["id"] == grades["id"]: raise ValueError("cohort mismatch")
        outcomes[case["id"]] = grades["useful"]
        coverage.update(c["coverageAxis"] for c in grades["components"])
        has_exact = False
        for row in item["response"]["results"]:
            exact = [c for c in row["knowledge"] if c["matchStrength"]=="verified-exact-transition"]
            if exact:
                has_exact = True
                exact_queries += 1
                any_applicable += any(c["applicability"]["status"]=="APPLICABLE" for c in exact)
                shown.update(c["applicability"]["status"] for c in exact)
        exact_cases += int(has_exact)
    print(path.name, "cases", sum(outcomes.values()),"axes",dict(coverage),"exactDisplayedQueries",exact_queries,
          "exactDisplayedCases",exact_cases,"exactCards",dict(shown),"anyApplicable",any_applicable)
    if previous:
        print("case changes", dict(Counter((previous[k],v) for k,v in outcomes.items())))
    previous = outcomes
