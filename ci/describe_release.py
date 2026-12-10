"""Bind the tested tarball to the released Core, MCP, Skill and data contracts."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import tarfile

from installed_release_guard import validate_lock, verify_direct_url


def check_bootstrap(archive, upstream):
    """The registry tarball and every offline package ship the same POSIX pin."""
    requirements = archive.extractfile("package/bin/posix-requirements.txt").read().decode()
    pins = [line for line in requirements.splitlines() if re.match(r"\s*deploom[-_.]+mcp\b", line, re.I)]
    if pins != [f'deploom-mcp @ {upstream["url"]} --hash=sha256:{upstream["sha256"]}']:
        raise ValueError("Packaged POSIX requirements differ from the reviewed MCP wheel")


def mcp_payload(archive, site, *, pip_lock=None):
    """Compare actual package bytes independently of pip's rewritten RECORD."""
    prefix = site + "/deploom_mcp/"
    origin = f'{site}/deploom_mcp-{pip_lock["version"]}.dist-info/direct_url.json' if pip_lock else None
    files = {}
    direct = None
    for member in archive:
        name = member.name.removeprefix("./")
        if name == origin:
            if not member.isfile() or direct is not None:
                raise ValueError("Invalid or duplicate pip origin")
            direct = json.load(archive.extractfile(member))
            verify_direct_url(direct, pip_lock)
        if name.startswith(prefix) and not member.isdir():
            key = name.removeprefix(prefix)
            if key in files or not member.isfile():
                raise ValueError("Invalid or duplicate bundled MCP file")
            files[key] = hashlib.file_digest(archive.extractfile(member), "sha256").hexdigest()
    if pip_lock and direct is None:
        raise ValueError("Missing pip origin in native archive")
    if not {"__init__.py", "resources/release-manifest.json", "_core/VERSION"} <= files.keys():
        raise ValueError("Incomplete MCP payload in package")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("wheel_lock", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("native", type=Path)
    args = parser.parse_args()
    upstream = validate_lock(json.loads(args.wheel_lock.read_bytes()))
    with tarfile.open(args.archive) as archive:
        expected = mcp_payload(archive, "package/runtime/Lib/site-packages")
        check_bootstrap(archive, upstream)
        pkg = json.load(archive.extractfile("package/package.json"))
        runtime = json.load(archive.extractfile("package/runtime-manifest.json"))
    if (pkg["name"] != "@levencode/deploom" or pkg["version"] != runtime["cliVersion"]
            or runtime["mcpWheelSha256"] != upstream["sha256"] or runtime["mcpVersion"] != upstream["version"]
            or runtime["coreRevision"] != upstream["coreRevision"]
            or os.environ["GITHUB_REF_NAME"] != "npm-v" + pkg["version"]):
        raise ValueError("Package identity does not match reviewed release inputs and tag")
    with args.archive.open("rb") as stream:
        integrity = hashlib.file_digest(stream, "sha512").digest()
    result = dict(schema=1, name=pkg["name"], version=pkg["version"], tarball=args.archive.name,
                  integrity="sha512-" + base64.b64encode(integrity).decode(), bytes=args.archive.stat().st_size,
                  repository="levencode-labs/deploom-npm", commit=os.environ["GITHUB_SHA"],
                  platform="win32-x64", python=runtime["python"], coreRevision=runtime["coreRevision"],
                  coreVersion=runtime["coreVersion"], mcp=upstream, skill=runtime["skill"],
                  solverSha256=runtime["solverSha256"],
                  dataSchemas={"osv": 1, "history": 1, "knowledge": 2}, blueprintSchema=runtime["blueprintSchemaVersion"])
    platform_archives = []
    for target in ("linux-x64", "linux-arm64", "darwin-arm64"):
        filename = f"deploom-{target}-{pkg['version']}.tgz"
        file = args.native / filename
        with tarfile.open(file) as tar:
            check_bootstrap(tar, upstream)
            package = json.load(tar.extractfile("package/package.json"))
            receipt = json.load(tar.extractfile("package/posix-offline.json"))
            if (package["name"] != pkg["name"] or package["version"] != pkg["version"]
                    or package["os"] != [target.split("-")[0]] or package["cpu"] != [target.split("-")[1]]
                    or receipt["target"] != target or receipt["version"] != pkg["version"]
                    or hashlib.file_digest(tar.extractfile("package/portable-runtime.tar.gz"), "sha256").hexdigest() != receipt["sha256"]):
                raise ValueError(f"Native package identity or runtime hash mismatch: {filename}")
            with tarfile.open(fileobj=tar.extractfile("package/portable-runtime.tar.gz"), mode="r|gz") as portable:
                if mcp_payload(portable, "lib/python3.13/site-packages", pip_lock=upstream) != expected:
                    raise ValueError(f"Native MCP payload differs from the Windows package: {filename}")
        with file.open("rb") as stream:
            digest = base64.b64encode(hashlib.file_digest(stream, "sha512").digest()).decode()
        platform_archives.append(dict(platform=target, tarball=filename, bytes=file.stat().st_size, integrity="sha512-" + digest))
    if set(args.native.glob("*.tgz")) != {args.native / entry["tarball"] for entry in platform_archives}:
        raise ValueError("Unexpected native archive in release inputs")
    result["platformArchives"] = platform_archives
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
