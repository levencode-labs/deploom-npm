"""Bind all four completed native archive qualifications to one candidate."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re

import stage

TARGETS = ("linux-x64", "linux-arm64", "darwin-arm64", "win32-x64")


def only(root, pattern):
    matches = list(root.rglob(pattern))
    if len(matches) != 1 or matches[0].is_symlink():
        raise ValueError(f"Expected exactly one retained {pattern} in {root.name}")
    return matches[0]


def aggregate(root, source):
    if not re.fullmatch(r"[a-f0-9]{40}", source):
        raise ValueError("Exact npm source commit is required")
    if {p.name for p in root.iterdir()} != {"cli-postmerge-" + target for target in TARGETS}:
        raise ValueError("The complete four-platform artifact matrix is required")
    expected = {"mcpVersion": stage.MCP_VERSION, "mcpHead": stage.MCP_HEAD, "coreVersion": "0.1.23",
                "coreHead": stage.CORE_HEAD, "wheelSha256": stage.WHEEL_SHA,
                "coreContentSha256": stage.CORE_CONTENT_SHA, "skillBundleSha256": stage.SKILL_SHA,
                "artifactId": stage.MCP_ARTIFACT, "mcpRunId": stage.MCP_RUN, "artifactSha256": stage.ARCHIVE_SHA}
    archives = []
    for target in TARGETS:
        directory = root / ("cli-postmerge-" + target)
        archive = only(directory, "*.tgz")
        name = f"levencode-deploom-{stage.NPM_VERSION}.tgz" if target == "win32-x64" else f"deploom-{target}-{stage.NPM_VERSION}.tgz"
        if archive.name != name:
            raise ValueError("Candidate archive platform/version differs")
        receipt_path = only(directory, "receipt.json")
        receipt = json.loads(receipt_path.read_bytes())
        staged = json.loads(only(directory, "stage-identity.json").read_bytes())
        identity = receipt.get("candidateRuntime", {})
        if (receipt.get("status") != "PASS" or receipt.get("scope") != "NONPUBLISHING_QUALIFICATION"
                or identity.get("status") != "EXACT_CANDIDATE_WHEEL_INSTALLED"
                or identity.get("runtimeReleaseAccepted") is not False or identity.get("sourceImportsAllowed") is not False
                or identity.get("installedArchiveFilesVerified", 0) <= 0
                or staged.get("npmVersion") != stage.NPM_VERSION
                or any(identity.get(key) != value or staged.get(key) != value for key, value in expected.items())):
            raise ValueError("Native receipt lacks exact installed candidate acceptance")
        digest = stage.charge(archive)
        if only(directory, "archive.sha256").read_text().split()[0] != digest:
            raise ValueError("Retained native archive digest differs")
        archives.append({"target": target, "name": archive.name, "sha256": digest,
                         "bytes": archive.stat().st_size, "receiptSha256": stage.charge(receipt_path),
                         "installedArchiveFilesVerified": identity["installedArchiveFilesVerified"]})
    return {"schema": 1, "status": "PASS", "scope": "NONPUBLISHING_QUALIFICATION",
            "npmCommit": source, "npmVersion": stage.NPM_VERSION, "runtime": expected, "archives": archives,
            "runtimeReleaseAccepted": False, "modelRuns": 0,
            "limitations": ["No model-assisted migration has been run.",
                            "Historical Windows MCP issue #53 is not resolved by these native archive checks."]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = aggregate(args.inputs, os.environ.get("GITHUB_SHA", ""))
    stage.encode(args.output, result)
    print(json.dumps(result, sort_keys=True))
