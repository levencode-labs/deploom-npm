"""Verify twenty pre-Codex environment legs without rewriting historical receipts.

The schema-1 ten-leg verifier is retained byte-for-byte in stage_b_receipts.py.
This schema binds browser, manager, runner family, actual runner image and all
104 expected scenario executions. It does not award knowledge or client acceptance.
"""
import argparse
import json
import os
import platform
import re
import subprocess
from pathlib import Path

from stage_b_receipts import (ROOT, NODE, SUITES, MANAGER_TOOLS, canonical, git,
                              input_manifest, node_version, read_json, require, sha256)

RUNNERS = {"ubuntu-22.04": ("Linux", "linux", "x64", "ubuntu22"),
           "windows-2025-vs2026": ("Windows", "win32", "x64", "win25-vs2026"),
           "macos-15": ("Darwin", "darwin", "arm64", "macos15")}
BROWSERS = {"chromium": ("chromium-headless-shell", "1194", "141.0.7390.37"),
            "firefox": ("firefox", "1495", "142.0.1"),
            "webkit": ("webkit", "2215", "26.0")}
EXPECTED = ({("package-managers", runner, manager, "none")
             for runner in RUNNERS for manager in MANAGER_TOOLS}
            | {("typescript-workspaces", runner, manager, "none")
               for runner in ("ubuntu-22.04", "windows-2025-vs2026") for manager in MANAGER_TOOLS}
            | {("typescript-workspaces", "macos-15", "npm", "none")}
            | {("react-ui", "ubuntu-22.04", "npm", "chromium"),
               ("react-ui", "windows-2025-vs2026", "npm", "chromium"),
               ("react-ui", "ubuntu-22.04", "npm", "firefox"),
               ("react-ui", "macos-15", "npm", "webkit")})
VERIFICATION_PATHS = ("ci/stage_b_expanded_receipts.py", "ci/stage_b_receipts.py",
                      ".github/workflows/stage-b-practical.yml", ".gitattributes")
WORKSPACE_CASES = {
    "baseline": "pass", "target-unchanged": "reject", "remove-baseurl-only": "reject",
    "target-patched": "pass", "missing-project-references": "reject",
    "declaration-contract-mismatch": "reject", "incremental-reference-rebuild": "pass",
    "stale-js-cannot-prove-build": "reject",
}
UI_VARIANTS = {"baseline", "upgraded-unfixed", "transition-fix-only", "route-fix-only", "both-fixes"}
MANAGER_CASES = {("prettier", "2.8.8", "3.0.0"), ("zod", "3.25.76", "4.6.7")}


def verification_inputs(root, commit):
    require(isinstance(commit, str) and re.fullmatch(r"[a-f0-9]{40}", commit), "Expected exact source commit")
    rows = []
    for path in VERIFICATION_PATHS:
        listing = git(root, "ls-tree", "-z", commit, "--", path)
        require(listing.endswith(b"\0") and listing.count(b"\0") == 1, "Verification source is missing")
        metadata, raw_path = listing[:-1].split(b"\t", 1)
        mode, kind, blob = metadata.decode("ascii").split()
        require(mode in {"100644", "100755"} and kind == "blob" and raw_path.decode() == path,
                "Verification input must be a regular tracked blob")
        raw = git(root, "cat-file", "blob", blob)
        rows.append({"path": path, "gitBlob": blob, "bytes": len(raw), "sha256": sha256(raw)})
    return sorted(rows, key=lambda row: row["path"])


def expected_cases(suite, browser):
    if suite == "typescript-workspaces":
        return set(WORKSPACE_CASES)
    if suite == "package-managers":
        return {f"{name}:{before}->{after}" for name, before, after in MANAGER_CASES}
    return {f"{variant}:{viewport}" for variant in UI_VARIANTS
            for viewport in (("desktop", "mobile") if browser == "chromium" else ("desktop",))}


def validate_report(report, key, inputs):
    suite, runner, manager, browser = key
    require(key in EXPECTED, "Unexpected matrix leg")
    require(isinstance(report, dict) and report.get("status") == "passed", "Execution report did not pass")
    prefix = SUITES[suite] + "/"
    retained = {row["path"][len(prefix):]: row for row in inputs}
    version, mode = MANAGER_TOOLS[manager]
    if suite == "package-managers":
        require(report.get("schemaVersion") == 1 and report.get("manager") == manager,
                "Execution manager identity changed")
        results = report.get("results")
        require(isinstance(results, list) and len(results) == 1, "Execution manager result missing")
        row = results[0]
        require(row.get("manager") == manager and row.get("managerVersion") == version
                and row.get("mode") == mode and row.get("status") == "passed", "Manager toolchain changed")
        cases = row.get("cases", [])
        actual = [f'{item.get("package")}:{item.get("from")}->{item.get("to")}' for item in cases]
        require(all(item.get("baseline") == "passed" and item.get("fixed") == "passed"
                    and item.get("revertedFixNegative") == "passed" and item.get("invalidInputNegative") == "passed"
                    for item in cases), "Manager behavior or negative control missing")
        runtime, expected_node = report.get("runtime", {}), NODE[1:]
    else:
        require(report.get("schema") == 2 and report.get("fixture") == "stageb-" + suite,
                "Execution suite identity changed")
        runtime = report.get("toolchain", {}) if suite == "typescript-workspaces" else report
        expected_node = NODE
        if suite == "typescript-workspaces":
            require(report.get("manager") == manager and runtime.get("manager") == manager
                    and runtime.get("managerVersion") == version and runtime.get("mode") == mode,
                    "Manager toolchain changed")
            locks = {"npm": "package-lock.json", "pnpm": "pnpm-lock.yaml", "yarn": "yarn.lock"}
            name = "workspace/" + locks[manager]
            require(report.get("workspaceLockPath") == name, "Workspace lock selection changed")
            bindings = {"fixtureSha256": "check.cjs", "toolchainLockSha256": "package-lock.json",
                        "workspaceLockSha256": name, "managerToolsLockSha256": "tools/package-lock.json"}
            for field, name in bindings.items():
                require(name in retained and report.get(field) == retained[name]["sha256"],
                        "Execution input binding changed: " + name)
            cases = report.get("cases", [])
            actual = [row.get("id") for row in cases]
            require(all(row.get("expected") == WORKSPACE_CASES.get(row.get("id"))
                        and ((row.get("build", {}).get("exit") == 0) == (row.get("expected") == "pass"))
                        for row in cases), "Workspace expected build result changed")
            stale = next((row for row in cases if row.get("id") == "stale-js-cannot-prove-build"), {})
            require(stale.get("accepted") is False and stale.get("emittedJsUnchanged") is True,
                    "Stale output negative control missing")
        else:
            require(report.get("browser") == browser, "Execution browser identity changed")
            tools = report.get("tools", {})
            distribution, revision, browser_version = BROWSERS[browser]
            require(tools.get("browserDistribution") == distribution and tools.get("browserRevision") == revision
                    and tools.get("browser") == browser_version and tools.get("playwright") == "1.56.1"
                    and tools.get("esbuild") == "0.25.10", "Browser toolchain changed")
            for field in ("browserBinarySha256", "browserLaunchFileSha256"):
                require(isinstance(tools.get(field), str) and re.fullmatch(r"[a-f0-9]{64}", tools[field]),
                        "Browser binary binding missing")
            if browser == "webkit":
                navigation = report.get("keyboardNavigation")
                require(isinstance(navigation, dict) and type(navigation.get("value")) is int and navigation == {
                    "scope": "application", "domain": "org.webkit.Playwright", "key": "AppleKeyboardUIMode",
                    "value": 2, "observation": "defaults-read"}, "WebKit keyboard navigation binding changed")
            cases = report.get("results", [])
            actual = [f'{row.get("variant")}:{row.get("viewport")}' for row in cases]
            require(all(row.get("keyboardInputAndTabOrder") == "passed" and row.get("horizontalOverflow") is False
                        and row.get("externalRequests") == 0 for row in cases), "Browser behavior control missing")
    require(runtime.get("node") == expected_node and runtime.get("platform") == RUNNERS[runner][1]
            and runtime.get("arch", runtime.get("architecture")) == RUNNERS[runner][2],
            "Execution runtime identity changed")
    require(len(actual) == len(set(actual)) and set(actual) == expected_cases(suite, browser),
            "Scenario set incomplete or changed")
    if suite != "typescript-workspaces":
        reported, seen = report.get("inputs"), set()
        require(isinstance(reported, list), "Execution input binding missing")
        for row in reported:
            name = row.get("path")
            require(name in retained and name not in seen and row.get("bytes") == retained[name]["bytes"]
                    and row.get("sha256") == retained[name]["sha256"], "Execution input binding changed")
            seen.add(name)
        required = {"check.cjs", "diagnostics.cjs", "package-lock.json"} if suite == "react-ui" else {"check.cjs"}
        require(required <= seen, "Required input binding missing")
    return sorted(actual)


def validate_runtime(row, runner):
    runtime = row.get("runtime", {})
    system, _, arch, image = RUNNERS[runner]
    require(runtime.get("node") == NODE and runtime.get("system") == system and runtime.get("arch") == arch,
            "Receipt runtime identity changed")
    require(runtime.get("imageOS") == image and isinstance(runtime.get("imageVersion"), str)
            and re.fullmatch(r"[A-Za-z0-9._-]{3,80}", runtime["imageVersion"]), "Runner image identity missing")


def capture(root, key, report_path, destination):
    suite, runner, manager, browser = key
    require(key in EXPECTED, "Unexpected matrix leg")
    require(platform.system() == RUNNERS[runner][0] and node_version() == NODE, "Capture runtime changed")
    commit = git(root, "rev-parse", "HEAD").decode().strip()
    subprocess.run(["git", "diff", "--exit-code", "HEAD", "--", SUITES[suite]], cwd=root, check=True, timeout=30)
    report, raw = read_json(report_path)
    require(report_path.resolve().parent == destination.resolve().parent, "Keep report beside receipt")
    inputs = input_manifest(root, commit, suite)
    verifier_inputs = verification_inputs(root, commit)
    scenarios = validate_report(report, key, inputs)
    for item in inputs + verifier_inputs:
        current = (root / item["path"]).read_bytes()
        require(len(current) == item["bytes"] and sha256(current) == item["sha256"], "Inputs changed during execution")
    run_id, attempt = os.environ.get("GITHUB_RUN_ID", ""), os.environ.get("GITHUB_RUN_ATTEMPT", "")
    require(run_id.isdigit() and attempt.isdigit() and int(attempt) > 0, "A real CI run identity is required")
    arch = {"AMD64": "x64", "x86_64": "x64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
    receipt = {"schema": 2, "matrix": "precodex-20", "suite": suite, "runner": runner,
               "manager": manager, "browser": browser, "status": "passed", "sourceCommit": commit,
               "workflow": {"runId": int(run_id), "attempt": int(attempt), "job": os.environ.get("GITHUB_JOB", ""),
                            "event": os.environ.get("GITHUB_EVENT_NAME", "")},
               "runtime": {"node": NODE, "system": platform.system(), "arch": arch,
                           "imageOS": os.environ.get("ImageOS"), "imageVersion": os.environ.get("ImageVersion")},
               "inputs": inputs, "inputManifestSha256": sha256(canonical(inputs)), "scenarioIds": scenarios,
               "verificationInputs": verifier_inputs, "verificationInputsSha256": sha256(canonical(verifier_inputs)),
               "execution": {"path": report_path.name, "bytes": len(raw), "sha256": sha256(raw)}}
    validate_runtime(receipt, runner)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(canonical(receipt))
    print(json.dumps({"leg": key, "sourceCommit": commit, "scenarioCount": len(scenarios)}))
    return receipt


def verify(root, directory, commit, run_id):
    seen, verified, manifests = set(), [], {}
    verifier_inputs = verification_inputs(root, commit)
    verifier_digest = sha256(canonical(verifier_inputs))
    for path in sorted(directory.rglob("receipt.json")):
        row, receipt_raw = read_json(path)
        key = tuple(row.get(field) for field in ("suite", "runner", "manager", "browser"))
        require(key in EXPECTED and key not in seen, "Unexpected or duplicate matrix leg")
        require(row.get("schema") == 2 and row.get("matrix") == "precodex-20"
                and row.get("status") == "passed", "Unsuccessful or legacy receipt")
        require(row.get("sourceCommit") == commit, "Receipt belongs to another source commit")
        workflow = row.get("workflow", {})
        require(workflow.get("runId") == run_id and type(workflow.get("attempt")) is int
                and workflow["attempt"] > 0, "Receipt belongs to another CI run")
        validate_runtime(row, key[1])
        require(row.get("verificationInputs") == verifier_inputs
                and row.get("verificationInputsSha256") == verifier_digest, "Verification input binding changed")
        if key[0] not in manifests:
            manifests[key[0]] = input_manifest(root, commit, key[0])
        inputs = manifests[key[0]]
        require(row.get("inputs") == inputs and row.get("inputManifestSha256") == sha256(canonical(inputs)),
                "Retained input binding changed")
        execution = row.get("execution", {})
        name = execution.get("path", "")
        require(isinstance(name, str) and re.fullmatch(r"[a-z0-9_-]+\.json", name), "Unsafe report path")
        report, raw = read_json(path.parent / name)
        require(len(raw) == execution.get("bytes") and sha256(raw) == execution.get("sha256"), "Report bytes changed")
        scenarios = validate_report(report, key, inputs)
        require(row.get("scenarioIds") == scenarios, "Receipt scenario binding changed")
        if key[0] == "react-ui":
            for result in report["results"]:
                if "screenshot" not in result:
                    continue
                screenshot = result["screenshot"]
                relative = screenshot.get("path", "")
                require(re.fullmatch(r"screenshots/[a-z-]+-(?:desktop|mobile)\.png", relative), "Unsafe screenshot path")
                require(sha256((path.parent / relative).read_bytes()) == screenshot.get("sha256"), "Screenshot bytes changed")
        seen.add(key)
        verified.append({"suite": key[0], "runner": key[1], "manager": key[2], "browser": key[3],
                         "runAttempt": workflow["attempt"], "runtime": row["runtime"], "scenarioIds": scenarios,
                         "scenarioCount": len(scenarios), "receiptSha256": sha256(receipt_raw),
                         "executionSha256": sha256(raw), "inputManifestSha256": row["inputManifestSha256"]})
    require(seen == EXPECTED, "Incomplete Stage B expanded matrix: " + repr(sorted(EXPECTED - seen)))
    total = sum(row["scenarioCount"] for row in verified)
    require(total == 104, "Expected all 104 scenario executions")
    return {"schema": 2, "matrix": "precodex-20", "status": "passed", "sourceCommit": commit, "runId": run_id,
            "requiredLegs": len(EXPECTED), "scenarioExecutions": total, "verifiedLegs": verified,
            "verificationInputs": verifier_inputs, "verificationInputsSha256": verifier_digest,
            "limitations": ["Synthetic fixtures, not recipient-project or Codex acceptance.",
                            "Firefox and WebKit desktop only; no native Safari or physical-device claim."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("capture")
    create.add_argument("--suite", choices=SUITES, required=True)
    create.add_argument("--runner", choices=RUNNERS, required=True)
    create.add_argument("--manager", choices=MANAGER_TOOLS, default="npm")
    create.add_argument("--browser", choices=["none", *BROWSERS], default="none")
    create.add_argument("--report", type=Path, required=True)
    create.add_argument("--output", type=Path, required=True)
    check = commands.add_parser("verify")
    check.add_argument("directory", type=Path)
    check.add_argument("--commit", required=True)
    check.add_argument("--run-id", type=int, required=True)
    check.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "capture":
        capture(ROOT, (args.suite, args.runner, args.manager, args.browser), args.report, args.output)
    else:
        result = verify(ROOT, args.directory, args.commit, args.run_id)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(canonical(result))
        print(json.dumps({key: value for key, value in result.items() if key != "verifiedLegs"}))


if __name__ == "__main__":
    main()
