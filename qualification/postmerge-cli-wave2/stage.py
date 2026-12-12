"""Qualify npm against the published second-wave wheel."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[2]
MCP_VERSION = "0.2.36"
MCP_HEAD = "435cd5be866336cc832aaa37163ba20cf8e58fff"
CORE_HEAD = "d9f6e149994c9587fe4c375d9e801008bf93e69d"
WHEEL_NAME = "deploom_mcp-0.2.36-py3-none-any.whl"
RELEASE_WHEEL_SHA = "762b090387d148fe5b3f547eeb940a642ed6a6a2a90348f727bab62695d31934"
RELEASE_URL = "https://github.com/levencode-labs/deploom-mcp/releases/download/v0.2.36/deploom_mcp-0.2.36-py3-none-any.whl"
RELEASE_RUN = 48946668937
CORE_CONTENT_SHA = "bbfc53fc9ae76486c574d8a4d359cb31777be285e4fadb30696ce1fd410088f8"
SKILL_SHA = "8d83db8e60c7cb84f4d9a9be4d57054d6383886cfb3aa886fc9eb457435c405c"
NPM_VERSION = "0.2.33"
PREVIOUS = "0.2.32"
PREVIOUS_INTEGRITY = "sha512-ZI8k2Flp35rwaXu8VyBEUVaEtv9+xj4xrh54qMG9/smVwxAxQ1kRd85YNSWa78Pu9ZwD4aZc9KsJVfxFYcigAw=="
PREVIOUS_ARCHIVES = {
    "deploom-darwin-arm64-0.2.32.tgz": "8ab86ef5b931d77f1afd3c5d0fba6e9c6b7faa5785aa45d35892dec10757aeaa",
    "deploom-linux-arm64-0.2.32.tgz": "078035b8ef964197a8331a5432b50f1ce05a003f139042f70c6a9eb7a95849f7",
    "deploom-linux-x64-0.2.32.tgz": "ea5f48c1ab5a1ea9a7af8fccf4c67d2f38aa6325680379f0dc47240a30434468",
    "levencode-deploom-0.2.32.tgz": "478b851fece8e6c116fe2e524084bc63657e47baa47c20e33383c24611a596b8"
}
PREVIOUS_CORE = "c82cc9ff459960f8e814516ef90a262243df32d6"
PREVIOUS_WHEEL = "b5f0d55a716e61e16b9a765f28ee52f32c54cf882abb4cc97e1a42e50c947269"
NPM_URL = "https://registry.npmjs.org/@levencode%2fdeploom"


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
    if integrity != PREVIOUS_INTEGRITY or tags.get("latest") != PREVIOUS:
        raise ValueError("Previous published package or latest tag differs")
    encode(output, {"scope": "STAGING_ONLY", "package": previous["name"], "candidateVersion": NPM_VERSION,
                    "candidateHttpStatus": 404, "previous": PREVIOUS, "previousIntegrity": integrity,
                    "publicDistTags": tags, "qualifiedAt": datetime.now(timezone.utc).isoformat()})


def wheel_identity(published):
    common = {"mcpVersion": MCP_VERSION, "mcpHead": MCP_HEAD, "coreVersion": "0.1.23",
              "coreHead": CORE_HEAD, "coreContentSha256": CORE_CONTENT_SHA, "skillBundleSha256": SKILL_SHA}
    if published:
        return {**common, "wheelSha256": RELEASE_WHEEL_SHA, "releaseUrl": RELEASE_URL, "mcpRunId": RELEASE_RUN}
    raise ValueError("Wave two requires the published wheel")


def verify_published_inputs(root):
    lock = json.loads((root / "ci/mcp-release.json").read_bytes())
    expected = {"repository": "levencode-labs/deploom-mcp", "version": MCP_VERSION,
                "tag": "v" + MCP_VERSION, "commit": MCP_HEAD, "coreRevision": CORE_HEAD,
                "url": RELEASE_URL, "sha256": RELEASE_WHEEL_SHA}
    if lock != expected:
        raise ValueError("published Windows MCP lock differs")
    lines = (root / "bin/posix-requirements.txt").read_text(encoding="utf-8").splitlines()
    pins = [line for line in lines if re.match(r"^\s*deploom[-_.]mcp\b", line, flags=re.I)]
    if pins != [f"deploom-mcp @ {RELEASE_URL} --hash=sha256:{RELEASE_WHEEL_SHA}"]:
        raise ValueError("published POSIX MCP lock differs")
    package = json.loads((root / "package.json").read_bytes())
    if (package["name"], package["version"]) != ("@levencode/deploom", NPM_VERSION):
        raise ValueError("source npm identity differs")


def verify_wheel(wheel, *, published=False):
    expected = wheel_identity(published)
    if wheel.name != WHEEL_NAME or wheel.is_symlink() or charge(wheel) != expected["wheelSha256"]:
        raise ValueError("candidate wheel name or digest differs")
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("candidate wheel contains duplicate members")
        identity = json.loads(archive.read("deploom_mcp/resources/release-manifest.json"))
        core = identity["core"]
        if (identity["mcpVersion"], core["version"], core["revision"]) != (MCP_VERSION, "0.1.23", CORE_HEAD):
            raise ValueError("embedded release identity differs")
        inventory = json.dumps(core["files"], sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        if (core["contentSha256"] != CORE_CONTENT_SHA or hashlib.sha256(inventory).hexdigest() != CORE_CONTENT_SHA
                or identity["skill"]["bundleSha256"] != SKILL_SHA):
            raise ValueError("embedded Core inventory or Skill identity differs")
        for path, digest in core["files"].items():
            raw = archive.read("deploom_mcp/_core/" + path)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError(f"bundled Core file does not match its manifest: {path}")
    return expected


def verify_installed_payload(wheel, installed_root):
    """Compare installed bytes with the pinned wheel independently of its RECORD."""
    installed_root = Path(installed_root).resolve()
    metadata = f"deploom_mcp-{MCP_VERSION}.dist-info/"
    count = 0
    package_members = set()
    package_directories = set()
    with zipfile.ZipFile(wheel) as archive:
        for name in archive.namelist():
            path = PurePosixPath(name)
            if (path.is_absolute() or ".." in path.parts or "\\" in name
                    or not name.startswith(("deploom_mcp/", metadata))):
                raise ValueError("candidate installed member path differs")
            if name.endswith("/") or name == metadata + "RECORD":
                continue  # pip regenerates RECORD; the actual payload is checked here.
            if name.startswith("deploom_mcp/"):
                package_members.add(name)
                package_directories.update(str(parent) for parent in path.parents if str(parent) != ".")
            target = installed_root / name
            if (target.is_symlink() or not target.resolve().is_relative_to(installed_root)
                    or target.read_bytes() != archive.read(name)):
                raise ValueError("candidate installed payload differs")
            count += 1
    # An additional native module can shadow a verified .py file. Checking only
    # the wheel's listed members or a rewritten installed RECORD is insufficient.
    for path in (installed_root / "deploom_mcp").rglob("*"):
        name = path.relative_to(installed_root).as_posix()
        if (path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())
                or (path.is_dir() and name not in package_directories)
                or (not path.is_dir() and (not path.is_file() or name not in package_members))):
            raise ValueError("candidate installed package contains an unlisted entry")
    if not count:
        raise ValueError("candidate installed payload is empty")
    return count


def installed(wheel, output, *, published=False):
    if os.environ.get("PYTHONPATH"):
        raise ValueError("candidate installed qualification forbids PYTHONPATH")
    identity = verify_wheel(wheel, published=published)
    import deploom_mcp
    from deploom_mcp.distribution import resolve_core_dir, release_manifest_path
    distribution = importlib.metadata.distribution("deploom-mcp")
    package = Path(deploom_mcp.__file__).resolve().parent
    if (package != Path(distribution.locate_file("deploom_mcp")).resolve()
            or package.parent.name not in {"site-packages", "dist-packages"}
            or distribution.version != MCP_VERSION or deploom_mcp.__version__ != MCP_VERSION
            or resolve_core_dir().resolve() != package / "_core"
            or release_manifest_path().resolve() != package / "resources/release-manifest.json"):
        raise ValueError("candidate runtime is not the installed bundled distribution")
    count = verify_installed_payload(wheel, package.parent)
    status = "EXACT_RELEASE_WHEEL_INSTALLED" if published else "EXACT_CANDIDATE_WHEEL_INSTALLED"
    encode(output, {**identity, "status": status,
                    "scope": "NONPUBLISHING_QUALIFICATION", "sourceImportsAllowed": False,
                    "runtimeReleaseAccepted": False, "installedArchiveFilesVerified": count})


def stage(wheel, registry_receipt, directory, *, published=False):
    identity = verify_wheel(wheel, published=published)
    data = json.loads(registry_receipt.read_bytes())
    if ((data["scope"], data["package"], data["candidateVersion"], data["candidateHttpStatus"], data["previous"])
            != ("STAGING_ONLY", "@levencode/deploom", NPM_VERSION, 404, PREVIOUS)):
        raise ValueError("registry staging version was not qualified")
    directory.mkdir()
    for name in ("README.md", "LICENSE"):
        shutil.copyfile(ROOT / name, directory / name)
    for name in ("ci", "bin", "vendor", "licenses"):
        shutil.copytree(ROOT / name, directory / name)
    if published:
        # The named release PR must qualify the checked-in inputs verbatim.
        shutil.copyfile(ROOT / "package.json", directory / "package.json")
        verify_published_inputs(directory)
        identity["npmCommit"] = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True, timeout=30).strip()
    else:
        raise ValueError("Release lock required")
    encode(directory / "stage-identity.json", {**identity, "npmVersion": NPM_VERSION,
                                               "scope": "NONPUBLISHING_QUALIFICATION"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("registry").add_argument("receipt", type=Path)
    inspect = commands.add_parser("wheel")
    inspect.add_argument("wheel", type=Path)
    pack = commands.add_parser("stage")
    pack.add_argument("wheel", type=Path)
    pack.add_argument("receipt", type=Path)
    pack.add_argument("destination", type=Path)
    check = commands.add_parser("installed")
    check.add_argument("wheel", type=Path)
    check.add_argument("output", type=Path)
    for action in (inspect, pack, check):
        action.add_argument("--published", action="store_true", required=True, help="Require the published MCP wheel")
    args = parser.parse_args()
    if args.command == "registry":
        registry(args.receipt)
    elif args.command == "wheel":
        if args.published:
            verify_published_inputs(ROOT)
        print(json.dumps(verify_wheel(args.wheel, published=args.published), sort_keys=True))
    elif args.command == "installed":
        installed(args.wheel, args.output, published=args.published)
    else:
        stage(args.wheel, args.receipt, args.destination, published=args.published)


if __name__ == "__main__":
    main()
