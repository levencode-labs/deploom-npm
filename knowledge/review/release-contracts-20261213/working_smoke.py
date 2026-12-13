"""Check seven public working examples using the installed reader's applicability API.

These checks inspect root inputs only. They do not sign data or qualify a release.
Run from the repository root using MCP 0.2.38, semantic-version 2.10.0 and PyYAML 6.0.3.

    dir=knowledge/review/release-contracts-20261213
    python "$dir/working_smoke.py" --candidate ../preview --live > replay.jsonl
    diff "$dir/working-examples.jsonl" replay.jsonl

Use --inputs instead of --live with cached CASE_ID/{base,head}/FILE trees.
This is an illustrative, hand-picked working set. The UNKNOWN examples show
where local workspace inputs or an override prevent safe use of a declaration.
The comparison on the head repeats the original source query as a control.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
from urllib.request import urlopen

from deploom_mcp.knowledge_contract_v2 import projection
from deploom_mcp.knowledge_observations import enrich
from deploom_mcp.knowledge_recommendations import applicability, project_observation
from semantic_version import NpmSpec, Version

from prepare import FIXTURE, record_id, require

TRAINING = Path("knowledge/review/receiving-20261213")
sys.path.insert(0, str(TRAINING))
from extract_training import read_pnpm, read_yarn, resolve

# The second value is the expected status with MCP 0.2.38 on the source root.
EXAMPLES = {
    "train-1bf456a3723118e9": ("react-dom", "APPLICABLE"),
    "train-1f531ba45f7494f3": ("@vitest/coverage-v8", "APPLICABLE"),
    "train-579059b51cb1b45a": ("@types/node", "APPLICABLE"),
    "train-991977b557537f23": ("vitest", "UNKNOWN"),
    "train-954451975240ea09": ("react-dom", "UNKNOWN"),
    "train-05031daa39abef32": ("@storybook/nextjs", "UNKNOWN"),
    "train-62d8dc7ed67b7fa0": ("vue-tsc", "UNKNOWN"),
}


def materialize(row, side, root, inputs):
    """Use a fresh root containing only files with recorded SHA-256 values."""
    leaf = Path(row["id"]) / side
    folder = root / leaf
    folder.mkdir(parents=True)
    require(row["manifest"] == "package.json", "root manifest required")
    for name, key in (("package.json", "Manifest"), (row["lock"], "Lock"), (".yarnrc.yml", "YarnConfig")):
        digest = row["sha256"][side + key]
        if digest is None:
            continue
        if inputs:
            raw = (inputs / leaf / name).read_bytes()
        else:
            url = f"https://raw.githubusercontent.com/{row['project']}/{row[side]}/{name}"
            with urlopen(url, timeout=45) as response:
                raw = response.read(6_000_001)
        require(len(raw) <= 6_000_000 and sha256(raw).hexdigest() == digest, f"changed {leaf / name}")
        (folder / name).write_bytes(raw)
    return folder


def locked(row, folder, name, fact, side):
    profile = row["profile"]
    manifest = json.loads((folder / "package.json").read_bytes())
    raw = (folder / row["lock"]).read_text(encoding="utf-8")
    if profile == "npm":
        entries = json.loads(raw)["packages"]
    elif profile == "pnpm":
        entries = read_pnpm(raw)
    else:
        _, entries = read_yarn(raw)
    direct = resolve(profile, manifest, entries, "package.json")
    index = int(side == "head")
    require(direct[name] == row["changes"][name][index], "unexpected owner version")
    dep = fact["dependency"]
    if dep == "undici-types":
        # The only non-direct child in these seven cases has a single locked
        # selector in the Classic files and the same range in both releases.
        require(profile == "yarn-classic" and fact["before"] == fact["target"], "different selector")
        return entries[dep + "@" + fact["target"]]
    require(direct[dep] == row["changes"][dep][index], "unexpected companion version")
    return direct[dep]


def verify(row, args, root, contracts, records, bindings):
    key = row["id"]
    name, expected = EXAMPLES[key]
    fact, = [f for f in contracts if f["package"] == name and key in f["cases"]]
    request = dict(package=name, from_version=fact["from"], to_version=fact["to"],
                   package_manager=row["profile"].split("-")[0])
    identity = record_id(fact)
    record, rules = records[identity], bindings[identity]
    card = projection({**record, "schema": 3, "applicability": rules}, "verified-exact-transition")
    card["packageManagers"] = record["packageManagers"]
    dep, target = fact["dependency"], fact["target"]
    require(f"{dep} {target}" in card["actions"][0], "missing actionable declaration")
    result = dict(case=key, project=row["project"], profile=row["profile"], id=identity,
                  dependency=dep, range=target)
    for side in ("base", "head"):
        folder = materialize(row, side, root, args.inputs)
        companion = locked(row, folder, name, fact, side)
        fits = NpmSpec(target).match(Version(companion))
        require(fits == (side == "head" or dep == "undici-types"), "unexpected lock comparison")
        path = str(folder)
        observed = enrich(project_observation(path), path, rules["predicates"], packages=[name, dep])
        report = applicability(card, request, observed)
        status = report["status"]
        wanted = "NOT_APPLICABLE" if side == "head" and expected == "APPLICABLE" else expected
        require(status == wanted, f"{key} {side} expected {wanted}, got {status}")
        reasons = [item.get("reason") for item in report["unknownConditions"] if item.get("reason")]
        result[side] = dict(status=status, locked=companion, fits=fits,
                            reason=observed.get("reason") or next(iter(reasons), None))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--live", action="store_true", help="fetch pinned public root files")
    source.add_argument("--inputs", type=Path, help="use cached root files")
    args = parser.parse_args()
    data = (TRAINING / "training.jsonl").read_bytes()
    require(sha256(data).hexdigest() == "037131002e3dc6b6bf1ac1d308257675c7922a386b2b905dc2826cffe8dc15bb",
            "training drift")
    rows = [r for r in map(json.loads, data.splitlines()) if r["id"] in EXAMPLES]
    require(len(rows) == len(EXAMPLES) and len({r["profile"] for r in rows}) == 5, "examples missing")
    folder = args.candidate / "knowledge"
    contracts = json.loads((Path(FIXTURE) / "contracts.json").read_bytes())["contracts"]
    records = {r["id"]: r for r in json.loads((folder / "v2/records.json").read_bytes())["records"]}
    bindings = {r["id"]: r["applicability"] for r in json.loads((folder / "v4/predicates.json").read_bytes())["bindings"]}
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(max_workers=4) as pool:
        def check(row):
            return verify(row, args, Path(tmp), contracts, records, bindings)
        for result in pool.map(check, rows):
            print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
