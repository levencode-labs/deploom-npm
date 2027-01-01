"""Offline advisory checks for frozen K1 and original Stage B root inputs."""
import argparse
import asyncio
from hashlib import sha256
from importlib import metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "knowledge/review/receiving-20261213"))
sys.path.insert(0, str(ROOT / "ci"))
from evaluate_receivers import require, verify
from installed_knowledge_candidate import verify_payload

LOCK = {"npm": "package-lock.json", "pnpm": "pnpm-lock.yaml", "yarn": "yarn.lock"}


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def projects(work):
    """Use only the original fixture generators. Never run a receiver command."""
    stage = ROOT / "research/stage-b"
    for line in (stage / "locks.sha256").read_text().splitlines():
        expected, file = line.split()
        require(digest(ROOT / file) == expected, "changed frozen Stage B lock")
    subprocess.run(["node", str(stage / "prepare.cjs"), str(work / "q1")], check=True, timeout=15)
    for name, manager in (("react", "yarn"), ("ts", "pnpm"), ("vue", "npm")):
        lock = LOCK[manager]
        base = work / "q1" / name
        for arm in ("before", "after"):
            if name == "vue":
                source = ROOT / "fixtures/vite8-vue-peer" / arm
                (base / arm).mkdir(parents=True)
                for file in ("package.json", lock):
                    (base / arm / file).write_bytes((source / file).read_bytes())
            else:
                frozen = stage / "locks" / f"{name}-{manager}-{arm}-{lock}"
                (base / arm / lock).write_bytes(frozen.read_bytes())
        yield f"q1-{name}", manager, base / "before", base / "after"
    k1 = ROOT / "fixtures/k1-profiles"
    for manager, lock in LOCK.items():
        base = work / "k1" / manager
        for arm in ("base", "target"):
            folder = base / arm
            folder.mkdir(parents=True)
            data = subprocess.check_output(
                ["node", "-e", "process.stdout.write(JSON.stringify(require('./matrix.cjs').manifest(process.argv[1])))",
                 arm], cwd=k1, timeout=15)
            (folder / "package.json").write_bytes(data)
            (folder / lock).write_bytes((k1 / "locks" / manager / arm / lock).read_bytes())
        yield "k1-" + manager, manager, base / "base", base / "target"


def pins(folder):
    pkg = json.loads((folder / "package.json").read_bytes())
    return {name: (section, version) for section in ("dependencies", "devDependencies")
            for name, version in pkg.get(section, {}).items()}


async def inspect(project, queries, info):
    from deploom_mcp.server import get_shared_migration_knowledge_batch_tool
    result = await get_shared_migration_knowledge_batch_tool(
        transitions=queries, project_path=str(project.resolve()))
    body = json.loads(result.content[0].text)
    require(body == result.structured_content and body["ok"] is True and body["status"] == "ready"
            and body["authority"] == "ADVISORY_ONLY" and body["snapshotSchema"] == 4
            and body["snapshotSource"] == "verified-pages" and body["freshness"] == "FRESH"
            and body["snapshotSha256"] == info["indexSha256"] and body["snapshotRevision"] == info["revision"]
            and body["sourceSha256"] == info["sourceSha256"], "untrusted or inconsistent response")
    require(body["projectObservation"]["manager"] == queries[0]["package_manager"], "manager mismatch")
    rows = body["results"]
    require(len(rows) == len(queries) and all(all(row[k] == v for k, v in q.items())
            for row, q in zip(rows, queries)), "changed batch")
    return rows


async def replay(case, manager, before, after, info):
    start, end = pins(before), pins(after)
    require(start.keys() == end.keys(), "fixture dependencies changed")
    queries = [dict(package=name, from_version=version, to_version=end[name][1], package_manager=manager)
               for name, (section, version) in start.items() if version != end[name][1]]
    require(queries, "no transitions")
    def inputs():
        return {f"{arm}/{path.relative_to(folder).as_posix()}": digest(path)
                for arm, folder in (("before", before), ("after", after))
                for path in folder.rglob("*") if path.is_file()}
    frozen = inputs()
    rows = await inspect(before, queries, info)
    # On a fully migrated root the old source must no longer be observed.
    stale = await inspect(after, queries, info)
    # Independently identify each new source with a forward, deliberately
    # unverified target. A missing diagnostic cannot pass the stale control.
    probes = [dict(q, from_version=q["to_version"], to_version="9999.0.0") for q in queries]
    reads = await inspect(after, probes, info)
    for probe, read in zip(probes, reads):
        require(read.get("diagnostic", {}).get("observedVersion") == probe["from_version"],
                f"{case} missing target lock observation")
    restored = await inspect(before, queries, info)
    require(frozen == inputs() and restored == rows, "input mutation or unstable replay")
    outcomes = []
    for query, row, negative in zip(queries, rows, stale):
        gap = row.get("diagnostic", {})
        name = query["package"]
        require(gap.get("observedVersion") == query["from_version"]
                and gap.get("declarationSection") == start[name][0]
                and gap.get("targetInDeclaredRange") is False, f"{case} missing root check for {name}")
        require(negative.get("diagnostic", {}).get("observedVersion") != query["from_version"]
                and all(c["applicability"]["status"] != "APPLICABLE" for c in negative["knowledge"]),
                f"{case} stale source accepted for {name}")
        outcomes.append({**query, "section": start[name][0], "reason": gap["reason"],
                         "exact": [{"id": c["id"], "status": c["applicability"]["status"]}
                                   for c in row["knowledge"] if c["matchStrength"] == "verified-exact-transition"]})
    return {"case": case, "files": frozen, "transitions": outcomes}


async def run(wheel, site):
    import deploom_mcp
    dist = metadata.distribution("deploom-mcp")
    package = Path(deploom_mcp.__file__).resolve().parent
    require(package == Path(dist.locate_file("deploom_mcp")).resolve()
            and deploom_mcp.__version__ == dist.version, "distribution mismatch")
    verify_payload(wheel, package.parent, dist.version)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp).resolve()
        fixtures = list(projects(work))
        cache = work / "cache"
        cache.mkdir()
        os.environ.update(DEPLOOM_MCP_RECORDS_DIR=str(cache), DEPLOOM_MCP_KNOWLEDGE_V4="1",
                          DEPLOOM_MCP_RECORDS_MIRROR_ONLY="1", DEPLOOM_MCP_PRIVATE_SCOPES="")
        info, _ = verify(cache, site / "v4")
        os.environ["DEPLOOM_MCP_LOCAL_CACHE_ONLY"] = "1"
        results = [await replay(*fixture, info) for fixture in fixtures]
        require(len(results) == 6 and sum(len(r["transitions"]) for r in results) == 14, "partial matrix")
        return {"scope": "STATIC_ROOT_CHECKS_ONLY", "wheel": digest(wheel), "version": dist.version,
                "snapshot": info["indexSha256"], "revision": info["revision"], "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("site", type=Path)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(args.wheel, args.site)), indent=2))
