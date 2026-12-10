"""Verify all four native archives against the reviewed wheel before tagging."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile
import zipfile

from describe_release import check_bootstrap, mcp_payload
from installed_release_guard import validate_lock


def verify(archives, wheel, lock, version):
    upstream = validate_lock(lock)
    with wheel.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != upstream["sha256"]:
            raise ValueError("Different MCP release wheel")
    expected = {}
    with zipfile.ZipFile(wheel) as zf:
        for f in zf.infolist():
            if f.filename.startswith("deploom_mcp/") and not f.is_dir():
                key = f.filename.removeprefix("deploom_mcp/")
                if key in expected:
                    raise ValueError("Duplicate wheel member")
                expected[key] = hashlib.sha256(zf.read(f)).hexdigest()
    targets = ["win32-x64", "linux-x64", "linux-arm64", "darwin-arm64"]
    checked = {}
    for target in targets:
        win = target == "win32-x64"
        stem = "levencode-deploom" if win else f"deploom-{target}"
        file = archives / f"{stem}-{version}.tgz"
        with tarfile.open(file) as outer:
            check_bootstrap(outer, upstream)
            if win:
                found = mcp_payload(outer, "package/runtime/Lib/site-packages")
            else:
                raw = outer.extractfile("package/portable-runtime.tar.gz")
                with tarfile.open(fileobj=raw, mode="r|gz") as inner:
                    found = mcp_payload(inner, "lib/python3.13/site-packages", pip_lock=upstream)
            if found != expected:
                raise ValueError(f"{target} bundled files differ from the published wheel")
        with file.open("rb") as stream:
            checked[target] = {"files": len(found), "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}
    return {"status": "PASS", "scope": "NONPUBLISHING_QUALIFICATION", "npmVersion": version,
            "mcpWheelSha256": upstream["sha256"], "archives": checked}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    parser.add_argument("wheel", type=Path)
    args = parser.parse_args()
    release = json.loads(Path("ci/mcp-release.json").read_bytes())
    version = json.loads(Path("package.json").read_bytes())["version"]
    print(json.dumps(verify(args.archives, args.wheel, release, version), indent=2, sort_keys=True))
