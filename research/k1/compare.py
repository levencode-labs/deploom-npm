"""Compare complete paired holdout runs. No source or recipient files in output."""
import argparse
from collections import Counter
import hashlib
import json
from math import ceil
from pathlib import Path


def load(root):
    data = json.loads((root / "results.json").read_bytes())
    raw = (root / "responses.jsonl").read_bytes()
    if hashlib.sha256(raw).hexdigest() != data["responsesSha256"]:
        raise ValueError("Response digest mismatch")
    responses = [json.loads(line) for line in raw.splitlines()]
    timings = json.loads((root / "performance.json").read_bytes())
    rows = data["cases"]
    ids = [r["id"] for r in rows]
    if (len(rows) != 75 or len(set(ids)) != 75 or set(ids) != set(timings)
            or ids != [r["id"] for r in responses] or data["edition"]["trust"] != "installed-publisher-key"
            or not all(r["trusted"] for r in rows)):
        raise ValueError("Incomplete or unverified cohort")
    items = [item for r in responses for item in r["response"]["results"]]
    if len(items) != 285:
        raise ValueError("Missing component")
    totals = data["summary"]
    metrics = dict(totals["overall"], errors=totals["errors"],
                   usefulByProfile={k: totals[k]["useful"] for k in
                                    ("npm", "pnpm", "yarn-classic", "yarn-berry", "yarn-pnp")},
                   application=Counter(c["applicability"]["status"] for item in items
                                       for c in item.get("knowledge", [])),
                   unknownDiagnostic=sum(i.get("diagnostic", {}).get("status") == "UNKNOWN" for i in items),
                   responsesSha256=data["responsesSha256"])
    for key in ["ms", "bytes"]:
        values = sorted(t[key] for t in timings.values())
        metrics[key] = {"p50": values[37], "p95": values[ceil(.95 * len(values)) - 1], "max": max(values)}
    return data, metrics, {r["id"] for r in rows if r["useful"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("current", type=Path)
    args = parser.parse_args()
    base, a, old = load(args.baseline)
    current, b, new = load(args.current)
    if (base["inputs"] != current["inputs"] or base["edition"] != current["edition"]
            or [r["id"] for r in base["cases"]] != [r["id"] for r in current["cases"]]):
        raise ValueError("Unpaired inputs")
    print(json.dumps(dict(baseline=base["runtime"], current=current["runtime"],
                          snapshot=current["edition"]["indexSha256"], revision=current["edition"]["revision"],
                          before=a, after=b, gains=sorted(new-old), losses=sorted(old-new)), indent=2))
