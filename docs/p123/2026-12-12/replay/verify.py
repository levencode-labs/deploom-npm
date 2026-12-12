"""Run from this directory to match the four receipts to the original readbacks."""
from pathlib import Path
import json

base = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def require(test, message):
    if not test:
        raise ValueError(message)


old = read(base.parent / "npm-031.json")
new = read(base.parent / "npm-032.json")
for report in [old, new]:
    require(report["status"] == "PASS" and report["provenanceVerified"] is True
            and report["hostImmutable"] is True, "Unverified readback")
artifacts = read(base / "artifacts.json")
targets = {"linux-x64": "linux-loopback-only", "linux-arm64": "linux-loopback-only",
           "darwin-arm64": "macos-loopback-only", "win32-x64": "proxy-observed"}
require(len(artifacts) == 4 and {z["name"] for z in artifacts} ==
        {"published-032-" + t for t in targets}, "Missing native targets")
for target, mode in targets.items():
    root = base / target
    inputs = read(root / "inputs.json")
    output = read(root / "receipt.json")
    expected = {}
    for source, field in [(old, "previous"), (new, "current")]:
        archive = source["archives"][target]
        expected[archive["name"]] = archive["sha256"]
        require(inputs[field] == source["commit"], target + " source")
    expected[new["mcp"]["url"].split("/")[-1]] = new["mcp"]["sha256"]
    require(inputs["target"] == target and inputs["sha256"] == expected, target + " bytes")
    require(output["status"] == "PASS" and output["egressBoundary"] == mode
            and output["proxyObservedRequests"] == [] and output["probePhase"] == "rollback-launch",
            target + " lifecycle")
    for step in ("previous", "recovery", "updated", "rollback"):
        identity = (new if step == "updated" else old)["mcp"]
        require(output["lifecycle"][step] == [identity["version"], identity["coreRevision"]], target + " " + step)
    rt = output["candidateRuntime"]
    require(rt["status"] == "EXACT_RELEASE_WHEEL_INSTALLED" and rt["sourceImportsAllowed"] is False
            and rt["wheelSha256"] == new["mcp"]["sha256"] and rt["mcpHead"] == new["mcp"]["commit"]
            and rt["skillBundleSha256"] == new["skillBundleSha256"]
            and rt["installedArchiveFilesVerified"] == 315, target + " runtime")
    require(output["corruption"] == {"invalidActiveVersionRejected": True,
                                    "changedInstalledBytesRejectedAtSetup": True}, target + " corruption")
    modes = output["installedKnowledgeModes"]
    require(all(modes[m]["status"] == "snapshot-unavailable" for m in ("offline", "mirror-only"))
            and modes["private"]["signed"]["status"] == "found"
            and modes["private"]["wrongDigest"]["status"] == "private-snapshot-unavailable"
            and modes["private"]["withoutOptIn"]["status"] == "skipped-private-scope", target + " data modes")
    print(target, "PASS", mode, rt["installedArchiveFilesVerified"])
