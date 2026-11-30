"""Retain one accepted artifact for a data-first freshness rollout.

Pins identify the already accepted postmerge reader, independently of subsequent
runtime/CLI release candidates. It has knowledge-data authority only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
from urllib.request import Request, urlopen
import zipfile

MCP_VERSION = "0.2.35"
MCP_HEAD = "0ff43ef1fcf4fdd050c75139c83bb3d633842dc2"
CORE_HEAD = "725cce877300630f1ebf1d4fb4402bbc1687c168"
WHEEL_NAME = f"deploom_mcp-{MCP_VERSION}-py3-none-any.whl"
WHEEL_SHA = "275cabb262e9192043f517f5c45cb2f66a0b168d400583d0a2a887a7e3c1810f"
ARCHIVE_SHA = "ba7dbe48c72f6e3f7d27cbaeac876446b0b868d3fd12f870c131a4c6db6af82a"
MCP_RUN = 46327460279
MCP_ARTIFACT = 15336900967
MCP_API = "https://api.github.com/repos/levencode-labs/deploom-mcp"


def charge(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encode(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def public_document(url):
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "DepLoom-qualification",
                                    "Cache-Control": "no-cache"})
    if url in (f"{MCP_API}/actions/runs/{MCP_RUN}", f"{MCP_API}/actions/artifacts/{MCP_ARTIFACT}"):
        if token := os.environ.get("GH_TOKEN"):
            request.add_unredirected_header("Authorization", "Bearer " + token)
    with urlopen(request, timeout=30) as response:
        if response.geturl() != url:
            raise ValueError("unexpected registry or artifact metadata redirect")
        return json.load(response)


def verify_artifact_metadata():
    run = public_document(f"{MCP_API}/actions/runs/{MCP_RUN}")
    artifact = public_document(f"{MCP_API}/actions/artifacts/{MCP_ARTIFACT}")
    if ((run["id"], run["head_sha"], run["head_branch"], run["conclusion"], run["status"], run["event"], run["path"])
            != (MCP_RUN, MCP_HEAD, "main", "success", "completed", "push", ".github/workflows/ci.yml")
            or artifact["id"] != MCP_ARTIFACT or artifact["name"] != "installed-candidate-distributions"
            or artifact["expired"] is not False or artifact["digest"] != "sha256:" + ARCHIVE_SHA
            or artifact["workflow_run"]["id"] != MCP_RUN or artifact["workflow_run"]["head_sha"] != MCP_HEAD):
        raise ValueError("artifact does not match the accepted knowledge reader workflow")


def verify_wheel(wheel):
    if wheel.name != WHEEL_NAME or charge(wheel) != WHEEL_SHA:
        raise ValueError("candidate wheel name or digest differs")
    with zipfile.ZipFile(wheel) as archive:
        identity = json.loads(archive.read("deploom_mcp/resources/release-manifest.json"))
        core = identity["core"]
        if (identity["mcpVersion"], core["version"], core["revision"]) != (MCP_VERSION, "0.1.23", CORE_HEAD):
            raise ValueError("embedded release identity differs")
        for path, expected in core["files"].items():
            raw = archive.read("deploom_mcp/_core/" + path)
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError(f"bundled Core file does not match its manifest: {path}")
    return {"mcpVersion": MCP_VERSION, "mcpHead": MCP_HEAD, "coreVersion": core["version"],
            "coreHead": CORE_HEAD, "wheelSha256": WHEEL_SHA}


def extract(archive, directory):
    if charge(archive) != ARCHIVE_SHA:
        raise ValueError("archive SHA-256 differs")
    directory.mkdir()
    with zipfile.ZipFile(archive) as stamped:
        match, = (row for row in stamped.infolist() if row.filename.rsplit("/", 1)[-1] == WHEEL_NAME)
        if match.is_dir() or match.file_size > 8 * 1024 * 1024:
            raise ValueError("unexpected wheel ZIP member")
        wheel = directory / WHEEL_NAME
        with stamped.open(match) as before, wheel.open("xb") as after:
            shutil.copyfileobj(before, after)
    report = verify_wheel(wheel)
    encode(directory / "inputs.json", {**report, "archiveSha256": ARCHIVE_SHA,
                                       "artifactId": MCP_ARTIFACT, "mcpRunId": MCP_RUN})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("artifact-metadata")
    unpack = commands.add_parser("extract")
    unpack.add_argument("archive", type=Path)
    unpack.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.command == "artifact-metadata":
        verify_artifact_metadata()
    else:
        extract(args.archive, args.destination)
