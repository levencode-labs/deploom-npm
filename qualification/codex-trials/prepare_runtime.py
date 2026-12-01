"""Stage and seal the qualified Linux archive for no-model Docker readiness.

Downloads and signed-cache materialization are separate explicit steps. This
helper never accesses credentials, downloads a package, or starts a model.
"""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "postmerge-cli"))
import stage as candidate


def load(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 4_000_000:
        raise ValueError("Expected a bounded regular JSON input")
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write("\n")


def accepted(manifest, npm_commit, archive):
    document = load(manifest)
    if (not re.fullmatch(r"[a-f0-9]{40}", npm_commit)
            or document.get("npmCommit") != npm_commit or document.get("status") != "PASS"
            or document.get("scope") != "NONPUBLISHING_QUALIFICATION"
            or document.get("runtimeReleaseAccepted") is not False
            or document.get("npmVersion") != candidate.NPM_VERSION):
        raise ValueError("An exact successful nonpublishing qualification is required")
    rows = document.get("archives", [])
    if len(rows) != 4 or {row.get("target") for row in rows} != {"linux-x64", "linux-arm64", "darwin-arm64", "win32-x64"}:
        raise ValueError("The complete accepted native matrix is required")
    expected = {"mcpVersion": candidate.MCP_VERSION, "mcpHead": candidate.MCP_HEAD,
                "coreVersion": "0.1.23", "coreHead": candidate.CORE_HEAD,
                "wheelSha256": candidate.WHEEL_SHA, "coreContentSha256": candidate.CORE_CONTENT_SHA,
                "skillBundleSha256": candidate.SKILL_SHA, "artifactId": candidate.MCP_ARTIFACT,
                "mcpRunId": candidate.MCP_RUN, "artifactSha256": candidate.ARCHIVE_SHA}
    if document.get("runtime") != expected:
        raise ValueError("Qualification runtime differs from the accepted candidate")
    row, = (row for row in rows if row["target"] == "linux-x64")
    if (archive.is_symlink() or not archive.is_file()
            or archive.name != row.get("name") or archive.stat().st_size != row.get("bytes")
            or candidate.charge(archive) != row.get("sha256")):
        raise ValueError("Linux archive differs from its accepted retained bytes")
    return document, row


def unpack(archive, destination):
    destination.mkdir()
    with tarfile.open(archive, "r:gz") as source:
        members = source.getmembers()
        if len(members) > 100_000 or sum(max(0, row.size) for row in members) > 2 * 1024**3:
            raise ValueError("Qualified archive exceeds extraction bounds")
        for row in members:
            name = PurePosixPath(row.name)
            if name.is_absolute() or ".." in name.parts or "\\" in row.name or row.isdev() or row.isfifo():
                raise ValueError("Unsafe qualified archive member")
        # Python's data filter also checks link targets and directory ownership.
        source.extractall(destination, members=members, filter="data")


def prepare(args):
    document, archive_row = accepted(args.acceptance, args.npm_commit, args.archive)
    candidate.verify_wheel(args.wheel)
    if not re.fullmatch(r"[a-f0-9]{64}", args.index_sha256):
        raise ValueError("Bind the exact deployed signed v3 index")
    if candidate.charge(args.pages / "v3/index.json") != args.index_sha256:
        raise ValueError("Pages index differs from the published readback identity")
    args.out.mkdir(parents=True, exist_ok=False)
    unpack(args.archive, args.out / "archive")
    package = args.out / "archive/package"
    offline = load(package / "posix-offline.json")
    if (offline.get("target"), offline.get("version")) != ("linux-x64", candidate.NPM_VERSION):
        raise ValueError("Unexpected portable runtime target")
    portable = package / "portable-runtime.tar.gz"
    if candidate.charge(portable) != offline.get("sha256"):
        raise ValueError("Portable runtime does not match the qualified archive inventory")
    source = args.out / "source"
    source.mkdir()
    unpack(portable, source / "runtime")
    python = source / "runtime/bin/python3.13"
    evidence = args.out / "evidence"
    evidence.mkdir()
    environment = {key: value for key, value in os.environ.items()
                   if key in {"PATH", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT"}}
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    subprocess.run([str(python), "-I", "-B", str(Path(candidate.__file__).resolve()), "installed",
                    str(args.wheel.resolve()), str((evidence / "installed-wheel.json").resolve())],
                   check=True, timeout=90, env=environment)
    artifacts = source / "artifacts"
    artifacts.mkdir()
    shutil.copyfile(args.archive, artifacts / "npm.tgz")
    shutil.copyfile(args.wheel, artifacts / "mcp.whl")
    knowledge = source / "knowledge"
    knowledge.mkdir()
    shutil.copyfile(args.pages / "v3/index.json", knowledge / "index.v3.json")
    skills = source / "skills"
    skills.mkdir()
    import docker_runner
    installed_skill = source / "runtime/lib/python3.13/site-packages/deploom_mcp/resources/skills/deploom-upgrade"
    if docker_runner.skill_contract(installed_skill)["bundleSha256"] != candidate.SKILL_SHA:
        raise ValueError("Installed Skill differs from the accepted canonical inventory")
    shutil.copytree(installed_skill, skills / "deploom")
    # The Skill's documented `python` command must name this exact interpreter.
    alias = source / "runtime/bin/python"
    python_alias = not alias.exists()
    if python_alias:
        shutil.copy2(python, alias)
    metadata = {"schema": 1,
                "runtimeBinding": {"npmArchiveSha256": archive_row["sha256"],
                                   "mcpWheelSha256": candidate.WHEEL_SHA, "mcpCommit": candidate.MCP_HEAD,
                                   "coreCommit": candidate.CORE_HEAD, "knowledgeIndexSha256": args.index_sha256,
                                   "skillBundleSha256": candidate.SKILL_SHA},
                "artifacts": {"npmArchiveSha256": "artifacts/npm.tgz", "mcpWheelSha256": "artifacts/mcp.whl",
                              "knowledgeIndexSha256": "knowledge/index.v3.json"},
                "mcpCommand": ["/deploom/runtime/bin/python3.13", "-I", "-B", "-m", "deploom_mcp.server"],
                "pythonExecutable": "/deploom/runtime/bin/python3.13",
                "helperExecutable": "/deploom/runtime/bin/deploom-workspace", "skillDirectory": "skills/deploom",
                "recordsDirectory": "knowledge/records", "osvDirectory": "knowledge/osv"}
    write(args.out / "runtime-metadata.json", metadata)
    write(evidence / "stage.json", {"status": "STAGED_NOT_SEALED", "modelCalls": 0,
                                    "npmCommit": document["npmCommit"], "runtime": document["runtime"],
                                    "archive": archive_row, "pythonAliasCopiedFromCandidate": python_alias,
                                    "remaining": "Materialize verified signed caches, seal and run Docker readiness"})


def seal(args):
    import docker_runner
    source = args.stage / "source"
    metadata = load(args.stage / "runtime-metadata.json")
    cache = load(args.stage / "evidence/cache.json")
    if (cache.get("status") != "READY" or cache.get("scope") != "LOCAL_MATERIALIZATION"
            or cache.get("publicNetworkRequests") != 0
            or cache.get("batch", {}).get("snapshotSha256") != metadata["runtimeBinding"]["knowledgeIndexSha256"]):
        raise ValueError("A successful exact-index signed cache materialization is required")
    docker_runner.materialize_runtime(source, args.out, args.stage / "evidence/materialization.json")
    result = docker_runner.seal_runtime(args.out, args.stage / "runtime-metadata.json")
    write(args.stage / "evidence/seal.json", result)
    image = args.image_id.read_text().strip()
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError("An immutable local production image ID is required")
    write(args.executor, {"schema": 1, "image": image, "runtimeRoot": str(args.out.resolve()),
                          "runtimeManifestSha256": result["runtimeManifestSha256"], "reasoningEffort": "medium"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    staged = commands.add_parser("stage")
    for name in ("acceptance", "archive", "wheel", "pages", "out"):
        staged.add_argument("--" + name, type=Path, required=True)
    staged.add_argument("--npm-commit", required=True)
    staged.add_argument("--index-sha256", required=True)
    sealed = commands.add_parser("seal")
    for name in ("stage", "out", "image-id", "executor"):
        sealed.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    prepare(args) if args.command == "stage" else seal(args)
