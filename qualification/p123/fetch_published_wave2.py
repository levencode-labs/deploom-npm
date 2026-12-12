"""Replay the published .32 to .33 upgrade and rollback with the wave-two probe."""
import argparse
import importlib.util
import json
from pathlib import Path
import platform
import re
import sys

import fetch_published_pair as pair
from read_components import MCP, MIB, get, parse, require
from read_npm import PLATFORMS, REPO, REPO_URL, PACKAGE, validate_lock

# Pin the reviewed tag target separately from the public report.
CURRENT = "a63892ac8747f3db3b68399bad0285b9170ec77d"
PUBLICATIONS = {
    "0.2.32": ("4b1dc1b452092294951eaf5ec86e6ea3cfddd9af", 48626992812),
    "0.2.33": ("8e7a3f1d469a04b5fce44641db7ddf4cebb7ae5c", 48951211246),
}
# SHA-256 of the serialized synthetic @qualification/renderer record created
# by postmerge-cli-wave2/installed.py from this release's align-react-renderers.
PRIVATE_FIXTURE = "9334ce319a808999f6ff548f8c8c1851c088a63b7452d64f96c8b16497cdfa8d"
RECEIPT = pair.ROOT / "docs/p123/npm-033/npm-033.json"
BOUNDARY = {"linux-x64": "linux-loopback-only", "linux-arm64": "linux-loopback-only",
            "darwin-arm64": "macos-loopback-only", "win32-x64": "proxy-observed"}

# read_npm and fetch_published_pair share the original stage. Do not replace it.
spec = importlib.util.spec_from_file_location(
    "published_wave2_stage", pair.ROOT / "qualification/postmerge-cli-wave2/stage.py")
wave = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wave)


def readback(path, commit, stage, channel):
    report = parse(path.read_bytes())
    version = stage.NPM_VERSION
    tag_object, run = PUBLICATIONS[version]
    require(report["schema"] == 1 and report["scope"] == "PUBLIC_NPM_READBACK_ONLY"
            and report["status"] == "PASS" and report["repository"] == REPO and report["name"] == PACKAGE
            and report["version"] == report["distTags"]["latest"] == version
            and report["commit"] == commit and report["releaseOnMain"] is True
            and report["tag"] == "npm-v" + version and report["tagObject"] == tag_object
            and report["run"] == f"{REPO_URL}/actions/runs/{run}"
            and report["release"] == f"{REPO_URL}/releases/tag/npm-v{version}"
            and report["hostImmutable"] is True and report["provenanceVerified"] is True
            and set(report["archives"]) == PLATFORMS, "PUBLISHED_READBACK")
    lock = validate_lock(report["mcp"])
    require(lock["commit"] == stage.MCP_HEAD and lock["version"] == stage.MCP_VERSION
            and lock["coreRevision"] == stage.CORE_HEAD == MCP[channel][0]
            and report["coreVersion"] == stage.wheel_identity(True)["coreVersion"]
            and report["embeddedManifestSha256"] == MCP[channel][1]
            and report["skillBundleSha256"] == stage.SKILL_SHA
            and lock["sha256"] == stage.RELEASE_WHEEL_SHA and lock["url"] == stage.RELEASE_URL,
            "PUBLISHED_COMPONENTS")
    for target, row in report["archives"].items():
        stem = "levencode-deploom" if target == "win32-x64" else "deploom-" + target
        require(row["name"] == f"{stem}-{version}.tgz" and re.fullmatch("[a-f0-9]{64}", row["sha256"])
                and type(row["bytes"]) is int and 0 < row["bytes"] <= 256 * MIB
                and re.fullmatch("sha512-[A-Za-z0-9+/]{86}==", row["integrity"]), "ARCHIVE_IDENTITY")
    registry = report["archives"]["win32-x64"]
    require(registry["sha256"] == report["registrySha256"]
            and report["registryTarball"] == f"https://registry.npmjs.org/{PACKAGE}/-/deploom-{version}.tgz"
            and registry["integrity"] == report["integrity"], "REGISTRY_BYTES")
    return report


def expected_inputs(target):
    require(re.fullmatch("[a-f0-9]{40}", CURRENT) and CURRENT != pair.COMMIT, "UNPINNED_RELEASE")
    old = readback(pair.SECOND, pair.COMMIT, pair.stage, "wave1")
    new = readback(RECEIPT, CURRENT, wave, "wave2")
    require(old["version"] == wave.PREVIOUS and old["integrity"] == wave.PREVIOUS_INTEGRITY
            and {a["name"]: a["sha256"] for a in old["archives"].values()} == wave.PREVIOUS_ARCHIVES,
            "PREVIOUS_ARCHIVES")
    require(new["mcpReleaseRun"] == f"https://github.com/levencode-labs/deploom-mcp/actions/runs/{wave.RELEASE_RUN}",
            "MCP_RELEASE_RUN")
    hashes = {row["name"]: row["sha256"] for row in (old["archives"][target], new["archives"][target])}
    hashes[wave.WHEEL_NAME] = wave.RELEASE_WHEEL_SHA
    return {"target": target, "previous": pair.COMMIT, "current": CURRENT, "sha256": hashes}


def fetch(target, out):
    arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}
    require(sys.platform + "-" + arch[platform.machine().lower()] == target, "RUNNER_TARGET")
    inputs = expected_inputs(target)
    out.mkdir()
    old = pair.archive(pair.SECOND, wave.PREVIOUS, pair.COMMIT, target, out)
    new = pair.archive(RECEIPT, wave.NPM_VERSION, CURRENT, target, out)
    wheel = out / wave.WHEEL_NAME
    wheel.write_bytes(get(wave.RELEASE_URL, 32 * MIB, "WHEEL"))
    wave.verify_wheel(wheel, published=True)
    require(inputs["sha256"] == {p.name: wave.charge(p) for p in (old, new, wheel)}, "DOWNLOADED_BYTES")
    (out / "inputs.json").write_text(json.dumps(inputs, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(inputs))


def verify(target, out):
    """Also works offline against the two files extracted from a retained native ZIP."""
    require(parse((out / "inputs.json").read_bytes()) == expected_inputs(target), "REPLAY_INPUTS")
    result = parse((out / "lifecycle/receipt.json").read_bytes())
    require(result["status"] == "PASS" and result["scope"] == "NONPUBLISHING_QUALIFICATION"
            and result["egressBoundary"] == BOUNDARY[target] and result["proxyObservedRequests"] == []
            and result["probePhase"] == "rollback-launch", "LIFECYCLE")
    old = [pair.stage.MCP_VERSION, pair.stage.CORE_HEAD]
    require(result["lifecycle"] == {"previous": old, "recovery": old, "rollback": old,
                                    "updated": [wave.MCP_VERSION, wave.CORE_HEAD]}, "ACTIVATED_RELEASES")
    runtime = result["candidateRuntime"]
    # The public MCP 0.2.36 readback verified 325 wheel entries including pip's regenerated RECORD.
    require(runtime["status"] == "EXACT_RELEASE_WHEEL_INSTALLED" and runtime["sourceImportsAllowed"] is False
            and runtime["runtimeReleaseAccepted"] is False and runtime["installedArchiveFilesVerified"] == 324
            and all(runtime[k] == v for k, v in wave.wheel_identity(True).items()), "INSTALLED_RUNTIME")
    require(result["corruption"]["invalidActiveVersionRejected"] is True
            and result["corruption"]["changedInstalledBytesRejectedAtSetup"] is True, "CORRUPTION")
    def no_result(status):
        return dict(status=status, snapshotSource=None, snapshotSha256=None, matchingCount=0)
    empty = dict(status="snapshot-unavailable", snapshotSource="none",
                 results=[no_result("snapshot-unavailable")])
    private = dict(signed=dict(status="found", snapshotSource="verified-private-local",
                               snapshotSha256=PRIVATE_FIXTURE, matchingCount=1),
                   wrongDigest=no_result("private-snapshot-unavailable"),
                   withoutOptIn=no_result("skipped-private-scope"))
    expected = {"offline": empty, "mirror-only": empty, "private": private}
    # Compare JSON types too. A boolean is not a valid match count.
    require(json.dumps(result["installedKnowledgeModes"], sort_keys=True) ==
            json.dumps(expected, sort_keys=True), "KNOWLEDGE")
    print(target, "PASS", BOUNDARY[target], runtime["installedArchiveFilesVerified"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=sorted(PLATFORMS))
    parser.add_argument("out", type=Path)
    parser.add_argument("--verify", action="store_true", help="Check saved inputs and lifecycle without downloading")
    args = parser.parse_args()
    (verify if args.verify else fetch)(args.target, args.out)
