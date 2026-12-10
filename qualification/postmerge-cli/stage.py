"""Qualify npm against the exact MCP CI artifact or the separately published wheel."""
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
MCP_VERSION = "0.2.35"
MCP_HEAD = "3cca15d1aa968464182fdd6efa172796eb92e873"
CORE_HEAD = "c82cc9ff459960f8e814516ef90a262243df32d6"
WHEEL_NAME = f"deploom_mcp-{MCP_VERSION}-py3-none-any.whl"
WHEEL_SHA = "43790abdb6787555f28727f184eee7485030974215038441b8bdb96c30b6d124"
ARCHIVE_SHA = "055f5d0a1ce168e3f188989ca16f6f94d3c31142a6d6742f015701cbbde8a6e9"
MCP_RUN = 48365381592
MCP_ARTIFACT = 16313534399
# The published wheel has a separate identity from the postmerge CI artifact.
RELEASE_WHEEL_SHA = "b5f0d55a716e61e16b9a765f28ee52f32c54cf882abb4cc97e1a42e50c947269"
RELEASE_URL = f"https://github.com/levencode-labs/deploom-mcp/releases/download/v{MCP_VERSION}/{WHEEL_NAME}"
RELEASE_RUN = 48525644203
CORE_CONTENT_SHA = "a772b5a22948d13ace9e21e88d785bd947ba825c20be81242d5b3d9c8bfd917a"
SKILL_SHA = "b0b7736e705ce670728e7c1718f961d56f53b4750a420bc5132c4681df10b250"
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
    if ((run["id"], run["head_sha"], run["head_branch"], run["conclusion"], run["status"], run["event"], run["path"])
            != (MCP_RUN, MCP_HEAD, "main", "success", "completed", "push", ".github/workflows/ci.yml")
            or artifact["id"] != MCP_ARTIFACT or artifact["name"] != "installed-candidate-distributions"
            or artifact["expired"] is not False or artifact["digest"] != "sha256:" + ARCHIVE_SHA
            or artifact["workflow_run"]["id"] != MCP_RUN or artifact["workflow_run"]["head_sha"] != MCP_HEAD):
        raise ValueError("artifact does not match the accepted public postmerge workflow")


def wheel_identity(published):
    common = {"mcpVersion": MCP_VERSION, "mcpHead": MCP_HEAD, "coreVersion": "0.1.23",
              "coreHead": CORE_HEAD, "coreContentSha256": CORE_CONTENT_SHA, "skillBundleSha256": SKILL_SHA}
    if published:
        return {**common, "wheelSha256": RELEASE_WHEEL_SHA, "releaseUrl": RELEASE_URL, "mcpRunId": RELEASE_RUN}
    return {**common, "wheelSha256": WHEEL_SHA, "artifactId": MCP_ARTIFACT, "mcpRunId": MCP_RUN,
            "artifactSha256": ARCHIVE_SHA}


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
        stage_ci_candidate(wheel, directory)
    encode(directory / "stage-identity.json", {**identity, "npmVersion": NPM_VERSION,
                                               "scope": "NONPUBLISHING_QUALIFICATION"})


def stage_ci_candidate(wheel, directory):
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("artifact-metadata")
    commands.add_parser("registry").add_argument("receipt", type=Path)
    inspect = commands.add_parser("wheel")
    inspect.add_argument("wheel", type=Path)
    unpack = commands.add_parser("extract")
    unpack.add_argument("archive", type=Path)
    unpack.add_argument("destination", type=Path)
    pack = commands.add_parser("stage")
    pack.add_argument("wheel", type=Path)
    pack.add_argument("receipt", type=Path)
    pack.add_argument("destination", type=Path)
    check = commands.add_parser("installed")
    check.add_argument("wheel", type=Path)
    check.add_argument("output", type=Path)
    for action in (inspect, pack, check):
        action.add_argument("--published", action="store_true", help="Require the published MCP wheel")
    args = parser.parse_args()
    if args.command == "artifact-metadata":
        verify_artifact_metadata()
    elif args.command == "registry":
        registry(args.receipt)
    elif args.command == "wheel":
        if args.published:
            verify_published_inputs(ROOT)
        print(json.dumps(verify_wheel(args.wheel, published=args.published), sort_keys=True))
    elif args.command == "extract":
        extract(args.archive, args.destination)
    elif args.command == "installed":
        installed(args.wheel, args.output, published=args.published)
    else:
        stage(args.wheel, args.receipt, args.destination, published=args.published)


if __name__ == "__main__":
    main()
