"""Fetch the two attested releases for the original P1 install/rollback probe."""
import argparse
import json
from pathlib import Path
import platform
import sys

from read_components import MIB, get, parse, require, sha
from read_npm import PLATFORMS, PREVIOUS, REPO_URL, stage, verify_integrity


ROOT = Path(__file__).resolve().parents[2]
FIRST = ROOT / "docs/p123/2026-12-10/npm-032/readback/stage-a-0.2.31.json"
SECOND = ROOT / "docs/p123/2026-12-12/npm-032.json"
COMMIT = "bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8"


def archive(receipt, version, commit, target, out):
    report = parse(receipt.read_bytes())
    require(report["version"] == version and report["commit"] == commit
            and report["tag"] == "npm-v" + version and report["status"] == "PASS"
            and report["hostImmutable"] is True and report["provenanceVerified"] is True
            and set(report["archives"]) == PLATFORMS, "PUBLISHED_RECEIPT")
    row = report["archives"][target]
    stem = "levencode-deploom" if target == "win32-x64" else "deploom-" + target
    name = f"{stem}-{version}.tgz"
    require(row["name"] == name and type(row["bytes"]) is int
            and 0 < row["bytes"] <= 256 * MIB, "ARCHIVE_METADATA")
    raw = get(f"{REPO_URL}/releases/download/npm-v{version}/{name}", row["bytes"], "ARCHIVE")
    require(sha(raw) == row["sha256"], "ARCHIVE_HASH")
    path = out / name
    path.write_bytes(raw)
    verify_integrity(path, row)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=sorted(PLATFORMS))
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}
    require(sys.platform + "-" + arch[platform.machine().lower()] == args.target, "RUNNER_TARGET")
    args.out.mkdir()
    old = archive(FIRST, "0.2.31", PREVIOUS, args.target, args.out)
    new = archive(SECOND, "0.2.32", COMMIT, args.target, args.out)
    wheel = args.out / stage.WHEEL_NAME
    wheel.write_bytes(get(stage.RELEASE_URL, 32 * MIB, "WHEEL"))
    stage.verify_wheel(wheel, published=True)
    evidence = {"target": args.target, "previous": PREVIOUS, "current": COMMIT,
                "sha256": {p.name: stage.charge(p) for p in (old, new, wheel)}}
    (args.out / "inputs.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence))


if __name__ == "__main__":
    main()
