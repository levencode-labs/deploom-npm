"""Replay selected training examples with one installed MCP and two isolated signed v4 mirrors."""
import argparse
import asyncio
from contextlib import nullcontext
from hashlib import sha256
from importlib import metadata
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from semantic_version import NpmSpec, Version
import yaml
import deploom_mcp
from deploom_mcp import server, shared_records_v2 as v2, shared_records_v4 as v4

TRAINING = "037131002e3dc6b6bf1ac1d308257675c7922a386b2b905dc2826cffe8dc15bb"
EDITIONS = {
    "production_r111": "1bffb260f2bef552eb52125601005b244d1a64d26320f0bc13eda5ed1e037b31",
    "test_candidate": "16ba087259d52652a64c9d6d313f1a7d03866778792c07e08309beb0a4d6c542",
}
# Illustrative, selected after reviewing training results. Never score as holdout.
CASES = [
    ("train-bdd18e049f660689", "@storybook/react-vite", "vite", "APPLICABLE"),
    ("train-7590ec31876b5241", "postcss-loader", "postcss", "APPLICABLE"),
    ("train-8dd0315c03e0f608", "sass-loader", "sass", "APPLICABLE"),
    ("train-991977b557537f23", "@vitest/coverage-v8", "vitest", "UNKNOWN"),
    ("train-c5fc21c02c7d5077", "@storybook/nextjs", "storybook", "UNKNOWN"),
    ("train-8ec2169e85d53899", "react-dom", "react", "UNKNOWN"),
    ("train-5ea35816c6121272", "vite-plugin-pwa", "workbox-window", "UNKNOWN"),
]
FILES = ("package.json", "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml",
         "pnpm-workspace.yaml", ".yarnrc.yml", ".npmrc", ".yarnrc", "bun.lock", "bun.lockb", "deno.lock")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(raw):
    return sha256(raw).hexdigest()


def installed(wheel):
    base = Path(deploom_mcp.__file__).resolve().parent.parent
    dist = metadata.distribution("deploom-mcp")
    require(Path(dist.locate_file("")).resolve() == base, "runtime is outside installed distribution")
    with ZipFile(wheel) as archive:
        files = [n for n in archive.namelist() if n.startswith("deploom_mcp/") and not n.endswith("/")]
        require("deploom_mcp/server.py" in files and all((base / n).read_bytes() == archive.read(n) for n in files),
                "installed MCP differs from supplied wheel")
    return dict(version=dist.version, wheelSha256=digest(wheel.read_bytes()), verifiedPackageFiles=len(files))


def target_peer(lock, raw, package, version, peer, spec):
    """Read the actual target lock's peer range independently of the recommendation."""
    if lock == "package-lock.json":
        item = json.loads(raw)["packages"]["node_modules/" + package]
        require(item["version"] == version, "npm target mismatch")
    else:
        loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
        doc = yaml.load(raw.replace(b"\r\n", b"\n").split(b"\n---\n")[-1], Loader=loader)
        if lock == "pnpm-lock.yaml":
            item = doc["packages"][package + "@" + version]
        else:
            key = package + "@npm:" + spec
            item, = [row for group, row in doc.items() if key in group.split(", ")]
            require(item["resolution"] == package + "@npm:" + version, "wrong Yarn target")
    return item["peerDependencies"][peer]


def materialize(source, row, package, peer, dest, training):
    base, head, lock, manifest = (row[k] for k in ("base", "head", "lock", "manifest"))
    parent = training.git(source.path, "cat-file", "-p", head).split(b"\n", 2)[1]
    require(parent == ("parent " + base).encode(), "wrong first parent")
    a, b = [source.snapshot(revision, lock) for revision in (base, head)]
    require(source.extract(a, b, lock, manifest) == row, "frozen case differs from Git objects")
    files = {}
    for name in sorted(set(FILES) | {manifest}):
        raw = source.read(base, name)
        if raw is not None:
            path = dest / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            files[name] = digest(raw)
    old, new = [json.loads(source.read(revision, manifest)) for revision in (base, head)]
    before, after = [training.resolve(row["profile"], obj, snap["index"], manifest)
                     for obj, snap in [(old, a), (new, b)]]
    x, y = before[peer], after[peer]
    target = after[package]
    selector = training.direct(old)[package]
    head_spec = training.direct(new)[package]
    constraint = target_peer(lock, source.read(head, lock), package, target, peer, head_spec)
    fits = NpmSpec(constraint)
    require(fits.match(Version(y)), "head peer fails declared constraint")
    query = dict(package=package, from_version=before[package], to_version=target,
                 package_manager=row["profile"].split("-")[0])
    facts = dict(peer=peer, before=x, after=y, targetPeerRange=constraint, baselinePeerFits=fits.match(Version(x)),
                 headPeerFits=True, peerRetained=(x == y), baseSelector=selector, headSelector=head_spec,
                 targetFitsBaseSelector=NpmSpec(selector).match(Version(target)))
    return dict(id=row["id"], project=row["project"], profile=row["profile"], manifest=manifest,
                base=base, head=head, url="https://github.com/" + row["project"] + "/commit/" + head,
                baseFiles=files, headLockSha256=row["sha256"]["headLock"], headManifestSha256=row["sha256"]["headManifest"],
                query=query, lockFacts=facts, install="UNKNOWN", behavior="UNKNOWN")


def import_edition(root, label, folder):
    folder = (folder / "v4").resolve()

    def read(name, limit):
        path = folder / name
        require(path.resolve().is_relative_to(folder) and not path.is_symlink(), "invalid shard path")
        with path.open("rb") as f:
            data = f.read(limit + 1)
        require(len(data) <= limit, "oversized mirror input")
        return data

    require(v4.refresh_from_mirror(root, read), "v4 mirror failed signature, freshness or shard validation")
    raw = read("index.json", 2**22)
    index = v4.verified_index(raw, read("index.sig", 4096))
    require(index["sourceSha256"] == EDITIONS[label], "unexpected signed source")
    return dict(revision=index["revision"], indexSha256=digest(raw), sourceSha256=index["sourceSha256"],
                records=index["recordCount"], publicKeySha256=digest(bytes.fromhex(v2.public_key_file.read_text().strip())))


async def ask(project, example, expected, edition, label):
    result = await server.get_shared_migration_knowledge_batch_tool(transitions=[example["query"]], project_path=str(project))
    data = result.structured_content
    require(not result.is_error and data["ok"] and data["freshness"] == "FRESH" and data["snapshotSchema"] == 4
            and data["snapshotSha256"] == edition["indexSha256"] and data["sourceSha256"] == edition["sourceSha256"],
            "unsigned, stale or mismatched MCP reply")
    row, = data["results"]
    exact = [c for c in row["knowledge"] if c["matchStrength"] == "verified-exact-transition"]
    out = dict(status=row["status"], exactRecordIds=[c["recordId"] for c in exact], diagnostic=row.get("diagnostic"))
    if label == "production_r111":
        require(not exact, "unexpected exact baseline recommendation")
        return out
    card, = [c for c in exact if c["recordId"].startswith("receiver13-peer-")]
    app = card["applicability"]
    require(app["status"] == expected and card["evidenceScope"]["level"] == "source-pinned-metadata",
            "unexpected candidate applicability or claim level")
    facts = example["lockFacts"]
    prefix = "Keep " if facts["baselinePeerFits"] else "Do not hold "
    action, = card["actions"]
    require(action.startswith(prefix + facts["peer"] + "@" + facts["before"] + " ") and
            facts["targetPeerRange"] in action, "advice does not match independently read target lock")
    if expected == "UNKNOWN":
        diagnostic = row["diagnostic"]
        require(diagnostic["status"] == "UNKNOWN" and diagnostic["observedVersion"] == example["query"]["from_version"]
                and diagnostic["targetInDeclaredRange"] == facts["targetFitsBaseSelector"]
                and diagnostic["nextProjectCheck"], "unverified selector diagnostic")
    out.update(recordId=card["recordId"], applicability=app["status"], action=action, verification=card["verification"],
               unknownReasons=sorted({x["reason"] for x in app["unknownConditions"]}), evidence=card["evidence"]["source"])
    return out


async def run(args):
    runtime = installed(args.wheel)
    raw = (args.review / "training.jsonl").read_bytes()
    require(digest(raw) == TRAINING, "changed training cohort")
    sys.path.insert(0, str(args.review.resolve()))
    import extract_training as training
    rows = {row["id"]: row for row in map(json.loads, raw.splitlines())}
    report = dict(scope="SELECTED_TRAINING_EXAMPLES_ONLY", runtime=runtime, cohortSha256=TRAINING,
                  editions={}, examples=[])
    with TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        for key, package, peer, _ in CASES:
            row = rows[key]
            source = training.Source(args.sources, row["project"])
            try:
                report["examples"].append(materialize(source, row, package, peer, root / key, training))
            finally:
                source.close()
        for label, site in [("production_r111", args.r111), ("test_candidate", args.candidate)]:
            db = root / label
            trust = nullcontext()
            if label == "test_candidate":
                pin = site / "test-public.hex"
                require(pin.read_text().strip() != v2.public_key_file.read_text().strip(), "expected isolated test key")
                trust = patch.object(v2, "public_key_file", pin.resolve())
            with trust, patch.dict(os.environ, DEPLOOM_MCP_RECORDS_DIR=str(db), DEPLOOM_MCP_KNOWLEDGE_V4="1",
                                   DEPLOOM_MCP_RECORDS_MIRROR_ONLY="1", DEPLOOM_MCP_PRIVATE_SCOPES=""):
                edition = report["editions"][label] = import_edition(db, label, site)
                os.environ["DEPLOOM_MCP_LOCAL_CACHE_ONLY"] = "1"
                for example, (_, _, _, state) in zip(report["examples"], CASES, strict=True):
                    path = root / example["id"]
                    example[label] = await ask(path, example, state, edition, label)
                    require(all(digest((path / name).read_bytes()) == h for name, h in example["baseFiles"].items()),
                            "input mutation")
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print("Verified", len(CASES), "selected training examples in two signed editions.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("review", "sources", "wheel", "r111", "candidate", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    asyncio.run(run(parser.parse_args()))
