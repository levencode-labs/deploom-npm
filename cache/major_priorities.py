"""Reproduce major-migration priorities from pinned manifests and reviewed evidence.

No network, package installation, fixture execution, or inferred evidence levels.
The frontend index is a fixed adoption sample, not the npm ecosystem population.
"""
import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

from evidence_scopes import annotate_corpus, canonical

ROOT = Path(__file__).resolve().parents[1]
INDEX = "knowledge/review/FRONTEND_PROJECT_INDEX.md"
SNAPSHOTS = "knowledge/review/frontend-index-inputs"
POLICY = "knowledge/review/major-priority-policy.json"
OUTPUT = "knowledge/review/major-priorities.json"
MARKDOWN = "knowledge/review/MAJOR_MIGRATION_PRIORITIES.md"
URL = re.compile(r"https://github\.com/([^/)]+/[^/)]+)/blob/([a-f0-9]{40})/[^) ]*package\.json")
DECLARED = re.compile(r"[~^]?([0-9]+)(?:\.[0-9x*]+){0,2}(?:[-+][\w.-]+)?\Z")
EXACT = re.compile(r"([0-9]+)\.[0-9]+\.[0-9]+(?:[-+][\w.-]+)?\Z")
QUALIFYING = {"fixture-behavior", "typecheck", "module-load"}
STRONG = {"fixture-behavior", "typecheck"}


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def adoption(root=ROOT):
    root = Path(root)
    index = (root / INDEX).read_text()
    urls = [URL.search(line).group() for line in index.splitlines()
            if line.startswith("| ") and URL.search(line)]
    require(len(urls) == len(set(urls)), "Duplicate indexed manifest")
    snapshot = json.loads((root / SNAPSHOTS / "manifest.json").read_bytes())
    require(set(snapshot) == {"schema", "indexSource", "entries"}
            and snapshot["schema"] == 1 and snapshot["indexSource"] == INDEX, "Invalid snapshot catalog")
    entries = snapshot["entries"]
    require([entry["url"] for entry in entries] == sorted(urls), "Index and retained manifest set differ")
    packages = defaultdict(lambda: {"repositories": set(), "majors": defaultdict(set)})
    for entry in entries:
        require(set(entry) == {"url", "path", "sha256", "bytes"}, "Invalid retained manifest entry")
        require(isinstance(entry["path"], str) and re.fullmatch(r"[A-Za-z0-9_.-]+\.json", entry["path"]),
                "Invalid retained manifest path")
        raw = (root / SNAPSHOTS / entry["path"]).read_bytes()
        require(len(raw) == entry["bytes"] and digest(raw) == entry["sha256"], "Retained manifest bytes changed")
        repository = URL.fullmatch(entry["url"]).group(1)
        data = json.loads(raw)
        for section in ("dependencies", "devDependencies"):
            dependencies = data.get(section, {})
            require(isinstance(dependencies, dict), "Invalid direct dependency section")
            for package, declaration in dependencies.items():
                require(isinstance(declaration, str), "Invalid dependency declaration")
                packages[package]["repositories"].add(repository)
                match = DECLARED.fullmatch(declaration)
                if match:
                    packages[package]["majors"][int(match[1])].add(repository)
    return packages, {"manifests": len(entries), "repositories": len({URL.fullmatch(url).group(1) for url in urls}),
                      "indexSha256": digest((root / INDEX).read_bytes()),
                      "snapshotCatalogSha256": digest((root / SNAPSHOTS / "manifest.json").read_bytes())}


def summarize(packages, rows, policy):
    require(set(policy) == {"schema", "packages"} and policy["schema"] == 1, "Invalid priority policy")
    require(len({item["package"] for item in policy["packages"]}) == len(policy["packages"]), "Duplicate priority package")
    result = []
    for item in policy["packages"]:
        require(set(item) == {"package", "nextCase"}, "Invalid priority item")
        package = item["package"]
        declared = packages.get(package, {"repositories": set(), "majors": {}})
        evidence = []
        for row in rows:
            level = row.get("evidenceScope", {}).get("level")
            if row["package"] != package or level not in QUALIFYING:
                continue
            for transition in row["verifiedTransitions"]:
                source, target = EXACT.fullmatch(transition["from"]), EXACT.fullmatch(transition["to"])
                require(source and target, "Non-exact evidence transition")
                a, b = int(source[1]), int(target[1])
                if b == a + 1 and a in declared["majors"] and b in declared["majors"]:
                    evidence.append({"recordId": row["id"], **transition, "level": level,
                                     "source": row["evidence"]["source"]})
        evidence.sort(key=lambda row: (row["level"] not in STRONG, -int(row["to"].split(".")[0]), row["recordId"]))
        result.append({"package": package, "repositories": len(declared["repositories"]),
                       "declaredMajors": {str(major): len(repositories) for major, repositories in sorted(declared["majors"].items())},
                       "covered": bool(evidence), "strongEvidence": any(row["level"] in STRONG for row in evidence),
                       "evidence": evidence, "nextCase": item["nextCase"]})
    return {"packages": result, "selected": len(result), "covered": sum(row["covered"] for row in result),
            "strongEvidence": sum(row["strongEvidence"] for row in result),
            "moduleLoadOnly": [row["package"] for row in result if row["covered"] and not row["strongEvidence"]],
            "gaps": [row["package"] for row in result if not row["covered"]]}


def build(root=ROOT):
    root = Path(root)
    require(Path.cwd().resolve() == root.resolve(), "Run from repository root")
    packages, sample = adoption(root)
    policy_raw = (root / POLICY).read_bytes()
    corpus = (root / "knowledge/v2/records.json").read_bytes()
    ledger = (root / "knowledge/v3/evidence-scopes.json").read_bytes()
    config = json.loads((root / "knowledge/coverage-inputs.json").read_bytes())
    scoped = annotate_corpus(corpus, ledger, trusted_commit=config["trustedCommit"])
    result = summarize(packages, json.loads(scoped)["records"], json.loads(policy_raw))
    return {"schema": 1, "sample": sample, "provenance": {"trustedCommit": config["trustedCommit"],
            "corpusSha256": digest(corpus), "evidenceLedgerSha256": digest(ledger),
            "policySha256": digest(policy_raw)}, **result}


def markdown(data):
    lines = ["# Major migration priorities", "", "Generated by `python cache/major_priorities.py`. [Machine-readable report](major-priorities.json).", "",
             f"The reviewed corpus covers **{data['covered']} of {data['selected']}** selected packages at an adjacent major boundary declared in the pinned index. "
             f"**{data['strongEvidence']}** have fixture-behavior or typecheck evidence. "
             "A module-load check counts separately and does not establish transformation, matcher behavior or recipient-project compatibility. "
             "Metadata-only and source-inspection cards, unmerged fixtures, and multi-major jumps do not satisfy this milestone.", "",
             f"Adoption is recomputed from **{data['sample']['manifests']} pinned manifests in {data['sample']['repositories']} repositories**. "
             "Count direct dependencies and devDependencies once per repository. Explicit single-major declarations establish major counts; "
             "catalogs, aliases and ambiguous ranges establish adoption only. The sample is fixed, not a population-wide ranking. "
             "Fixture versions are exact lockfile versions; a range or nearby version pair is not an executed transition.", "",
             "| Package | Repositories | Declared majors (repositories) | Counted exact evidence | Next case to investigate |",
             "| --- | ---: | --- | --- | --- |"]
    for row in data["packages"]:
        majors = ", ".join(f"{key} ({value})" for key, value in row["declaredMajors"].items())
        evidence = row["evidence"]
        label = "—" if not evidence else f"[{evidence[0]['from']} → {evidence[0]['to']} ({evidence[0]['level']})]({evidence[0]['source']})"
        lines.append(f"| `{row['package']}` | {row['repositories']} | {majors} | {label} | {row['nextCase']} |")
    gaps = ", ".join(f"`{package}`" for package in data["gaps"]) or "None in this fixed selection."
    module = ", ".join(f"`{package}`" for package in data["moduleLoadOnly"]) or "None."
    lines += ["", "## Remaining evidence gaps", "", "Adjacent-major gaps: " + gaps, "", "Module-load only: " + module, "",
              "These counts apply to the admitted corpus. Qualification candidates do not enter the count until their immutable fixture source "
              "is a trusted ancestor and every record has a valid explicit evidence review. Recipient-project and archive outcomes remain separate.", "",
              "## Reproduction", "", "```sh", "python cache/major_priorities.py", "python cache/major_priorities.py --check", "```", "",
              "Use the consumer and dependencies pinned by `.github/actions/setup-cache-consumer`. Generation verifies every retained manifest digest, "
              "the exact index URL set, source ancestry, all fixture input bytes and record reviews. It performs no network calls or fixture runs. "
              "CI rejects stale output. Change `major-priority-policy.json` to adjust the reviewed selection or next investigations; "
              "do not edit the generated count or table manually.", "",
              f"Corpus SHA-256: `{data['provenance']['corpusSha256']}`. "
              f"Snapshot catalog SHA-256: `{data['sample']['snapshotCatalogSha256']}`.", ""]
    return "\n".join(lines).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    value = build()
    for name, raw in ((OUTPUT, canonical(value)), (MARKDOWN, markdown(value))):
        destination = ROOT / name
        if args.check:
            require(destination.exists() and destination.read_bytes() == raw, "Stale generated priority report: " + name)
        else:
            destination.write_bytes(raw)
    print(json.dumps({key: value[key] for key in ("covered", "selected", "strongEvidence", "gaps", "moduleLoadOnly")}, sort_keys=True))


if __name__ == "__main__":
    main()
