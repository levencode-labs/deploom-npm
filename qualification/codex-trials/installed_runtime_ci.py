"""Qualify a pinned installed runtime, with signed caches and zero model calls."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import sys
import zipfile

from prepare_runtime import HERE, candidate, load, write

NPM_API = "https://api.github.com/repos/levencode-labs/deploom-npm"
NPM_RELEASES = "https://github.com/levencode-labs/deploom-npm/releases/download"
LINUX_ARCHIVE = f"deploom-linux-x64-{candidate.NPM_VERSION}.tgz"
MIB = 1024**2


def download(url, output, limit, *, digest=None, token=None):
    command = ["curl", "--disable", "--silent", "--show-error", "--fail", "--location",
               "--proto", "=https", "--proto-redir", "=https", "--max-time", "180",
               "--max-filesize", str(limit), "--output", str(output)]
    auth = None
    if token is not None:
        if not token.isascii() or not all(c.isalnum() or c in "_-." for c in token):
            raise ValueError("Invalid GitHub Actions token format")
        command.extend(["--config", "-"])
        auth = f'header = "Authorization: Bearer {token}"\n'
    environment = {key: value for key, value in os.environ.items() if key != "GH_TOKEN"}
    result = subprocess.run([*command, url], input=auth, text=True, env=environment, timeout=185)
    if result.returncode or not 0 < output.stat().st_size <= limit:
        raise ValueError(f"Exact input download failed: {output.name}")
    if digest is not None and candidate.charge(output) != digest:
        raise ValueError(f"Input digest mismatch: {output.name}")


def extract_archive(archive, destination, *, member=None):
    with zipfile.ZipFile(archive) as source:
        entries = [item for item in source.infolist() if not item.is_dir()]
        if member is not None:
            entries = [item for item in entries if PurePosixPath(item.filename).name == member]
            if len(entries) != 1:
                raise ValueError(f"Expected one exact ZIP member: {member}")
        else:
            entries = [item for item in entries if item.filename.startswith(("v1/", "v2/", "v3/"))]
        if (not entries or len(entries) > 1024 or len(entries) != len({item.filename for item in entries})
                or sum(item.file_size for item in entries) > 512 * MIB):
            raise ValueError("Unexpected ZIP inventory")
        for item in entries:
            path = PurePosixPath(item.filename)
            if (path.is_absolute() or ".." in path.parts or path.as_posix() != item.filename
                    or "\\" in item.filename or ":" in item.filename
                    or stat.S_IFMT(item.external_attr >> 16) not in (0, stat.S_IFREG)):
                raise ValueError("Unsafe ZIP member")
            target = destination / (member or path)
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.open(item) as before, target.open("xb") as after:
                shutil.copyfileobj(before, after)


def pinned_run(binding, workflow, root, token, *, expected_event):
    receipt = root / f"run-{binding['run']}.json"
    download(f"{NPM_API}/actions/runs/{binding['run']}", receipt, MIB, token=token)
    run = load(receipt)
    if ((run["id"], run["head_sha"], run["head_branch"], run["event"], run["status"],
         run["conclusion"], run["path"]) !=
            (binding["run"], binding["source"], "main", expected_event, "completed", "success", workflow)):
        raise ValueError("Expected the pinned successful main workflow run")


def pinned_artifact(binding, pin, root, token):
    url = f"{NPM_API}/actions/artifacts/{pin['id']}"
    receipt = root / f"artifact-{pin['id']}.json"
    download(url, receipt, MIB, token=token)
    row = load(receipt)
    if ((row["id"], row["name"], row["digest"], row["expired"],
         row["workflow_run"]["id"], row["workflow_run"]["head_sha"]) !=
            (pin["id"], pin["name"], "sha256:" + pin["sha256"], False, binding["run"], binding["source"])):
        raise ValueError("Artifact metadata differs from the accepted binding")
    size = row["size_in_bytes"]
    if not 0 < size <= 512 * MIB:
        raise ValueError("Unexpected artifact size")
    archive = root / f"{pin['name']}.zip"
    download(url + "/zip", archive, size, digest=pin["sha256"], token=token)
    return archive


def acquire(pins, out):
    out.mkdir(parents=True)
    token = os.environ.get("GH_TOKEN")
    if not token:
        raise ValueError("The workflow requires a read-only Actions token")
    npm, knowledge = pins["npm"], pins["knowledge"]
    pinned_run(npm, ".github/workflows/postmerge-cli-qualification.yml", out, token, expected_event="push")
    pinned_run(knowledge, ".github/workflows/cache-pages.yml", out, token, expected_event="workflow_run")
    for pin, member in ((npm["acceptance"], "unified-candidate.json"), (npm["linux"], LINUX_ARCHIVE)):
        extract_archive(pinned_artifact(npm, pin, out, token), out, member=member)
    extract_archive(pinned_artifact(knowledge, knowledge["pages"], out, token), out / "pages")

    candidate.verify_artifact_metadata()
    archive = out / "mcp.zip"
    download(f"{candidate.MCP_API}/actions/artifacts/{candidate.MCP_ARTIFACT}/zip", archive, 32 * MIB,
             digest=candidate.ARCHIVE_SHA, token=token)
    candidate.extract(archive, out / "mcp")
    osv = knowledge["osv"]
    release = f"{NPM_RELEASES}/{osv['tag']}"
    (out / "osv").mkdir()
    manifest = out / "osv/manifest.json"
    download(release + "/manifest.json", manifest, 8192, digest=osv["manifestSha256"])
    asset = f"npm-{osv['sha256']}.sqlite.gz"
    if load(manifest)["asset"] != asset:
        raise ValueError("OSV manifest does not name its pinned asset")
    download(f"{release}/{asset}", out / "osv" / asset, 512 * MIB, digest=osv["sha256"])
    write(out / "input-binding.json", {**pins, "core": candidate.CORE_HEAD, "mcp": candidate.MCP_HEAD,
                                      "mcpRun": candidate.MCP_RUN, "mcpArtifact": candidate.MCP_ARTIFACT,
                                      "mcpZipSha256": candidate.ARCHIVE_SHA,
                                      "modelCalls": 0, "runtimeReleaseAccepted": False})


def qualify(pins, inputs, out, image_id):
    binding = load(inputs / "input-binding.json")
    if any(binding.get(key) != value for key, value in pins.items()):
        raise ValueError("Installed runtime inputs differ from the current pins")
    prepared = out / "stage"
    pages = inputs / "pages"
    knowledge = pins["knowledge"]
    index = knowledge["indexSha256"]
    python = sys.executable
    prepare = str(HERE / "prepare_runtime.py")
    subprocess.run([python, prepare, "stage", "--acceptance", str(inputs / "unified-candidate.json"),
                    "--npm-commit", pins["npm"]["source"], "--archive", str(inputs / LINUX_ARCHIVE),
                    "--wheel", str(inputs / "mcp" / candidate.WHEEL_NAME), "--pages", str(pages),
                    "--index-sha256", index, "--out", str(prepared)], check=True)
    source = prepared / "source"
    osv = knowledge["osv"]
    import pwd
    nonroot = pwd.getpwuid(os.geteuid())
    if nonroot.pw_uid == 0:
        raise ValueError("Qualification requires an unprivileged runner user")
    # Keep the real cache verifier offline at both the socket hook and kernel boundary.
    subprocess.run(["sudo", "-n", "unshare", "--net", "--", "runuser", "-u", nonroot.pw_name, "--",
                    "env", "-i", str(source / "runtime/bin/python3.13"), "-I", "-B",
                    str(HERE / "materialize_runtime_cache.py"), "--pages", str(pages),
                    "--records", str(source / "knowledge/records"), "--osv", str(source / "knowledge/osv"),
                    "--osv-input", str(inputs / "osv"), "--expected-index-sha256", index,
                    "--expected-revision", str(knowledge["revision"]), "--expected-records", str(knowledge["records"]),
                    "--expected-osv-tag", osv["tag"], "--expected-osv-sha256", osv["sha256"],
                    "--output", str(prepared / "evidence/cache.json")], check=True)
    executor = out / "executor.json"
    subprocess.run([python, prepare, "seal", "--stage", str(prepared), "--out", str(out / "sealed"),
                    "--image-id", str(image_id), "--executor", str(executor)], check=True)
    readiness = out / "runtime-readiness.json"
    subprocess.run([python, str(HERE / "docker_runner.py"), "check-runtime",
                    "--config", str(executor), "--out", str(readiness)], check=True)
    report = load(readiness)
    if report["status"] != "PASS_RUNTIME_NO_MODEL" or report["modelCalls"] != 0:
        raise ValueError("Installed runtime readiness receipt was not accepted")
    write(out / "qualification.json", {"status": report["status"], "scope": pins["scope"],
                                       "runtimeBinding": load(prepared / "runtime-metadata.json")["runtimeBinding"],
                                       "runtimeManifestSha256": load(executor)["runtimeManifestSha256"],
                                       "knowledgeRevision": knowledge["revision"], "knowledgeRecords": knowledge["records"],
                                       "modelCalls": 0, "runtimeReleaseAccepted": False})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("acquire").add_argument("--out", type=Path, required=True)
    ready = commands.add_parser("qualify")
    for option in ("inputs", "out", "image-id"):
        ready.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    pins = load(HERE / "installed-runtime-pins.json")
    if args.command == "acquire":
        acquire(pins, args.out.resolve())
    else:
        qualify(pins, args.inputs.resolve(), args.out.resolve(), args.image_id.resolve())


if __name__ == "__main__":
    main()
