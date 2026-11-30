"""Bind the postmerge MCP artifact and stage a nonpublishing npm qualification."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[2]
MCP_VERSION = "0.2.35"
MCP_HEAD = "0ff43ef1fcf4fdd050c75139c83bb3d633842dc2"
CORE_HEAD = "725cce877300630f1ebf1d4fb4402bbc1687c168"
WHEEL_NAME = f"deploom_mcp-{MCP_VERSION}-py3-none-any.whl"
WHEEL_SHA = "275cabb262e9192043f517f5c45cb2f66a0b168d400583d0a2a887a7e3c1810f"
ARCHIVE_SHA = "ba7dbe48c72f6e3f7d27cbaeac876446b0b868d3fd12f870c131a4c6db6af82a"
MCP_RUN = 46327460279
MCP_ARTIFACT = 15336900967
NPM_VERSION = "0.2.32"
PREVIOUS = "0.2.31"
NPM_URL = "https://registry.npmjs.org/@levencode%2fdeploom"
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


def registry(output):
    # A transport error, 403, or stale absence from a version list is insufficient.
    try:
        public_document(f"{NPM_URL}/{NPM_VERSION}")
    except HTTPError as error:
        if error.code != 404 or error.geturl() != f"{NPM_URL}/{NPM_VERSION}":
            raise
        json.load(error)
    else:
        raise ValueError(f"candidate version {NPM_VERSION} is already occupied")
    tags = public_document(NPM_URL)["dist-tags"]
    previous = public_document(f"{NPM_URL}/{PREVIOUS}")
    integrity = previous["dist"]["integrity"]
    if (previous["name"], previous["version"]) != ("@levencode/deploom", PREVIOUS):
        raise ValueError("previous release identity differs")
    if not re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", integrity):
        raise ValueError("previous release integrity missing")
    encode(output, {"scope": "STAGING_ONLY", "package": previous["name"], "candidateVersion": NPM_VERSION,
                    "candidateHttpStatus": 404, "previous": PREVIOUS, "previousIntegrity": integrity,
                    "publicDistTags": tags, "qualifiedAt": datetime.now(timezone.utc).isoformat()})


def verify_artifact_metadata():
    run = public_document(f"{MCP_API}/actions/runs/{MCP_RUN}")
    artifact = public_document(f"{MCP_API}/actions/artifacts/{MCP_ARTIFACT}")
    if ((run["id"], run["head_sha"], run["head_branch"], run["conclusion"]) != (MCP_RUN, MCP_HEAD, "main", "success")
            or artifact["id"] != MCP_ARTIFACT or artifact["name"] != "installed-candidate-distributions"
            or artifact["expired"] is not False or artifact["digest"] != "sha256:" + ARCHIVE_SHA
            or artifact["workflow_run"]["id"] != MCP_RUN or artifact["workflow_run"]["head_sha"] != MCP_HEAD):
        raise ValueError("artifact does not match the accepted public postmerge workflow")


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


def stage(wheel, registry_receipt, directory):
    identity = verify_wheel(wheel)
    data = json.loads(registry_receipt.read_bytes())
    if ((data["scope"], data["package"], data["candidateVersion"], data["candidateHttpStatus"], data["previous"])
            != ("STAGING_ONLY", "@levencode/deploom", NPM_VERSION, 404, PREVIOUS)):
        raise ValueError("registry staging version was not qualified")
    directory.mkdir()
    for name in ("README.md", "LICENSE"):
        shutil.copyfile(ROOT / name, directory / name)
    for name in ("ci", "bin", "vendor", "licenses"):
        shutil.copytree(ROOT / name, directory / name)
    package = json.loads((ROOT / "package.json").read_bytes())
    if package["version"] != PREVIOUS:
        raise ValueError("source npm version changed")
    package["version"] = NPM_VERSION
    encode(directory / "package.json", package)
    lock = directory / "bin/posix-requirements.txt"
    original = lock.read_text(encoding="utf-8")
    new, count = re.subn(r"^deploom-mcp @ https://github\.com/levencode-labs/deploom-mcp/releases/download/"
                         r"v0\.2\.34/deploom_mcp-0\.2\.34-py3-none-any\.whl --hash=sha256:38bf385854cedb97734d5f86d38803d2bba49ce106a1e36d3bded2b89cabc5ad$",
                         lambda _: f"deploom-mcp @ {wheel.resolve().as_uri()} --hash=sha256:{WHEEL_SHA}",
                         original, flags=re.M)
    if count != 1:
        raise ValueError("published POSIX pin differs")
    lock.write_text(new, encoding="utf-8", newline="\n")
    encode(directory / "stage-identity.json", {**identity, "npmVersion": NPM_VERSION,
                                               "scope": "NONPUBLISHING_QUALIFICATION"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("artifact-metadata")
    commands.add_parser("registry").add_argument("receipt", type=Path)
    commands.add_parser("wheel").add_argument("wheel", type=Path)
    unpack = commands.add_parser("extract")
    unpack.add_argument("archive", type=Path)
    unpack.add_argument("destination", type=Path)
    pack = commands.add_parser("stage")
    pack.add_argument("wheel", type=Path)
    pack.add_argument("receipt", type=Path)
    pack.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.command == "artifact-metadata":
        verify_artifact_metadata()
    elif args.command == "registry":
        registry(args.receipt)
    elif args.command == "wheel":
        print(json.dumps(verify_wheel(args.wheel), sort_keys=True))
    elif args.command == "extract":
        extract(args.archive, args.destination)
    else:
        stage(args.wheel, args.receipt, args.destination)


if __name__ == "__main__":
    main()
