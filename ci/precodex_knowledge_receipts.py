"""Verify nine source-bound native knowledge reports before coverage admission.

This verifies retained report transport and the complete fixed case set. Actual
execution additionally requires the inspected successful GitHub jobs; arbitrary
JSON is not an execution attestation or recipient-project acceptance.
"""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "fixtures/precodex-major-contracts/"
EXPECTED = {"angular", "babel", "i18next", "jest-dom", "testing-library", "typescript", "vite-react", "vue", "webpack"}
BROWSER_CASES = {"angular", "typescript", "vite-react", "vue", "webpack"}
CONTROLS = {
    "angular": "wrong-provider-builds-but-changes-visible-result",
    "babel": "missing-consumer-transform",
    "i18next": "missing-resource-falls-back",
    "jest-dom": "wrong-DOM-content-fails-real-Jest",
    "testing-library": "missing-DOM-peer",
    "typescript": "failed-typecheck-cannot-reuse-stale-output",
    "vite-react": "Babel-filter-excluding-consumer-loses-transform-in-dev-and-build",
    "vue": "missing-event-mutation-does-not-increment",
    "webpack": "false-fallback-builds-but-runtime-fails",
}
CONTROL_SETS = {
    "angular": [CONTROLS["angular"]],
    "babel": ["missing-arrow-transform", CONTROLS["babel"]],
    "i18next": ["old-generated-key-falls-back", CONTROLS["i18next"]],
    "jest-dom": [CONTROLS["jest-dom"]],
    "testing-library": [CONTROLS["testing-library"], "absent-button-query", "old-label-after-click"],
    "typescript": ["baseline-emitted-Node-and-browser", "held-removed-baseUrl", "repaired-emitted-Node-and-browser",
                   "typecheck-does-not-prove-Node-alias-resolution", "bundler-without-alias-rejects-import", CONTROLS["typescript"]],
    "vite-react": [CONTROLS["vite-react"]],
    "vue": [CONTROLS["vue"], "unmount-removes-button"],
    "webpack": [CONTROLS["webpack"]],
}
QUALIFIER_PATHS = (".github/workflows/precodex-knowledge.yml", "ci/install_precodex_fixtures.py")


def require(value, message):
    if not value:
        raise ValueError(message)


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


def read_json(raw):
    require(len(raw) <= 1_000_000, "Report exceeds byte bound")
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "Duplicate report JSON key")
        return result
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], timeout=30)


def source_inputs(root, commit):
    require(isinstance(commit, str) and re.fullmatch(r"[a-f0-9]{40}", commit), "Expected exact source commit")
    listing = git(root, "ls-tree", "-rz", "--long", commit, "--", PREFIX)
    entries = [item for item in listing.split(b"\0") if item]
    require(40 < len(entries) <= 128, "Unexpected fixture input set")
    files, payloads = [], {}
    total = 0
    for item in entries:
        header, name = item.split(b"\t", 1)
        mode, kind, oid, size = header.split()
        require(mode in {b"100644", b"100755"} and kind == b"blob", "Non-regular fixture input")
        name = name.decode("utf-8")
        require(name.startswith(PREFIX), "Unexpected fixture input path")
        size = int(size)
        total += size
        require(0 <= size <= 2_000_000 and total <= 64_000_000, "Fixture input exceeds byte bound")
        raw = git(root, "cat-file", "blob", oid.decode())
        require(len(raw) == size, "Fixture input size differs from Git metadata")
        files.append({"path": name, "sha256": sha256(raw), "bytes": len(raw)})
        payloads[name[len(PREFIX):]] = raw
    return sorted(files, key=lambda row: row["path"]), payloads


def validate_report(report, inputs, payloads, commit, run_id):
    require(isinstance(report, dict) and report.get("schema") == 1, "Unknown knowledge report schema")
    require(report.get("sourceCommit") == commit and report.get("sourceClean") is True, "Unqualified source identity")
    require(report.get("inputs") == inputs, "Fixture input manifest differs from Git")
    # The source checker uses JSON.stringify in this exact field order.
    serialized = json.dumps(inputs, separators=(",", ":"), ensure_ascii=False).encode()
    require(report.get("inputSha256") == sha256(serialized), "Fixture input manifest digest differs")
    require((report.get("platform"), report.get("arch"), report.get("node")) == ("linux", "x64", "v24.18.0"),
            "Unqualified runtime")
    workflow = report.get("workflow", {})
    require(workflow.get("runId") == str(run_id) and isinstance(workflow.get("attempt"), str)
            and re.fullmatch(r"[1-9][0-9]*", workflow["attempt"]), "Wrong workflow run or attempt")
    manifest = read_json(payloads["cases.json"])
    require(set(manifest["cases"]) == EXPECTED and manifest["node"] == "24.18.0" and manifest["npm"] == "11.16.0",
            "Frozen knowledge case set or toolchain changed")
    tool_manifest = read_json(payloads["tools/package.json"])
    require(report.get("tools") == {"dependencies": tool_manifest["dependencies"],
                                    "lockSha256": sha256(payloads["tools/package-lock.json"])}, "Tool identity changed")
    cases = report.get("cases")
    require(isinstance(cases, list) and len(cases) == 1, "Native job must contain exactly one case")
    case = cases[0]
    identity = case.get("id")
    require(identity in EXPECTED and case.get("status") == "passed", "Missing or failed knowledge case")
    expected = manifest["cases"][identity]
    require(all(case.get(key) == expected[key] for key in ("package", "from", "to")), "Relabelled transition")
    profiles = [{"dependencies": read_json(payloads[arm + "/package.json"])["dependencies"],
                 "lockSha256": sha256(payloads[arm + "/package-lock.json"])} for arm in expected["arms"]]
    require(case.get("profiles") == profiles, "Installed profile identity changed")
    require(case.get("negatives", case.get("scenarios", [])) == CONTROL_SETS[identity], "Independent control set changed")
    if identity in BROWSER_CASES:
        browser = case.get("browser", {})
        require({key: browser.get(key) for key in ("name", "distribution", "version", "playwright")} == {
            "name": "Chromium", "distribution": "chromium-headless-shell", "version": "141.0.7390.37", "playwright": "1.56.1"},
            "Unqualified browser identity")
        require(isinstance(browser.get("binarySha256"), str) and re.fullmatch(r"[a-f0-9]{64}", browser["binarySha256"]),
                "Missing launched browser digest")
    else:
        require("browser" not in case, "Unexpected browser claim")
    if identity == "vue":
        require(case.get("baseline") == case.get("repair") == {"text": "Count 1", "errors": []}, "Vue behavior changed")
        require(case.get("held", {}).get("errors") == ["Vue is not a constructor"], "Vue held control changed")
    if identity == "i18next":
        require(case.get("baseline") == case.get("repair") == "Hallo <strong>Ada</strong>"
                and case.get("held") == "Hello <strong>Ada</strong>", "Translation behavior changed")
    if identity == "vite-react":
        good = {"beforeClick": "Consumer transformed 0", "afterClick": "Consumer transformed 1"}
        bad = {"beforeClick": "__BABEL_LABEL__ 0", "afterClick": "__BABEL_LABEL__ 1"}
        require(case.get("baseline") == case.get("repair") == {"development": good, "production": good}
                and case.get("held") == {"development": bad, "production": bad}, "Vite behavior changed")
    return case


def verify(root, directory, commit, run_id):
    root, directory = Path(root), Path(directory)
    require(type(run_id) is int and run_id > 0, "Expected workflow run ID")
    inputs, payloads = source_inputs(root, commit)
    files = sorted(directory.rglob("execution.json"))
    require(len(files) == len(EXPECTED), "Incomplete or duplicate knowledge matrix")
    seen, verified, browser_digests = set(), [], set()
    for path in files:
        require(path.is_file() and not path.is_symlink(), "Non-regular execution report")
        with path.open("rb") as stream:
            raw = stream.read(1_000_001)
        report = read_json(raw)
        case = validate_report(report, inputs, payloads, commit, run_id)
        identity = case["id"]
        require(identity not in seen, "Duplicate knowledge case")
        seen.add(identity)
        if "browser" in case:
            browser_digests.add(case["browser"]["binarySha256"])
        verified.append({"case": identity, "package": case["package"], "from": case["from"], "to": case["to"],
                         "manager": "npm", "platform": "Linux", "executionSha256": sha256(raw),
                         "runAttempt": int(report["workflow"]["attempt"]),
                         "report": path.relative_to(directory).as_posix(),
                         **({"browser": case["browser"]} if "browser" in case else {})})
    require(seen == EXPECTED and len(browser_digests) == 1, "Incomplete case set or inconsistent browser archive")
    qualifiers = [{"path": name, "sha256": sha256(git(root, "show", f"{commit}:{name}"))} for name in QUALIFIER_PATHS]
    return {"schema": 1, "matrix": "precodex-knowledge-9", "status": "passed", "sourceCommit": commit,
            "runId": run_id, "requiredLegs": len(EXPECTED), "verifiedLegs": sorted(verified, key=lambda row: row["case"]),
            "qualifierInputs": qualifiers, "fixtureInputSha256": sha256(canonical(inputs)),
            "limitations": ["Minimal consumer fixtures, not complete recipient projects.",
                            "Linux x64 with Chromium headless shell only; no physical-device claim.",
                            "Report transport verification is not a standalone execution attestation."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = verify(ROOT, args.directory, args.commit, args.run_id)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(canonical(result))
    print(json.dumps({key: result[key] for key in ("matrix", "status", "sourceCommit", "runId", "requiredLegs")}))


if __name__ == "__main__":
    main()
