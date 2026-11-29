"""Replay an unchanged application check across the baseline, held peer and repair."""
import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

from profiles import CASES, ROOT, dependencies, manifests, profile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def execute(argv, work):
    result = subprocess.run(argv, cwd=work, capture_output=True, timeout=180)
    output = result.stdout + result.stderr
    return result.returncode, output, {
        "command": [Path(argv[0]).name, *argv[1:]], "exitCode": result.returncode,
        "outputSha256": digest(output),
    }


def checked(argv, work):
    code, output, receipt = execute(argv, work)
    if code:
        raise RuntimeError(output.decode(errors="replace")[-3000:])
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-locks", action="store_true")
    parser.add_argument("--result", required=True, type=Path)
    args = parser.parse_args()
    npm, node = shutil.which("npm.cmd" if platform.system() == "Windows" else "npm"), shutil.which("node")
    flags = ["--strict-peer-deps", "--ignore-scripts", "--no-audit", "--no-fund", "--registry=https://registry.npmjs.org/"]
    if not npm or not node:
        raise RuntimeError("Node and npm required")
    versions = [subprocess.check_output([tool, "--version"], text=True).strip() for tool in (node, npm)]
    if versions != ["v24.18.0", "11.16.0"]:
        raise ValueError(f"Toolchain differs: {versions}")
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    inputs = [ROOT / "app-check.cjs", ROOT / "cases.json", ROOT / "profiles.py", Path(__file__).resolve(), *sorted((ROOT / "app").iterdir())]
    report = {"source": source, "node": versions[0], "npm": versions[1],
              "platform": platform.system(), "arch": platform.machine(),
              "checkInputs": {str(p.relative_to(ROOT).as_posix()): digest(p.read_bytes()) for p in inputs},
              "profiles": {}, "cases": {}}
    if args.prepare_locks:
        for folder in manifests():
            lock = folder / "package-lock.json"
            if lock.exists():
                raise ValueError("Lock already exists: " + str(lock))
            checked([npm, "install", "--package-lock-only", *flags], folder)
    # Run each identical locked application profile once. Both arms refer to its complete receipt.
    for case in CASES:
        for version, peer in ((case["source"], case["held"]), (case["target"], case["repaired"])):
            folder = profile(case, version, peer)
            key = folder.relative_to(ROOT).as_posix()
            if key in report["profiles"]:
                continue
            with tempfile.TemporaryDirectory() as temp:
                work = Path(temp)
                lock = (folder / "package-lock.json").read_bytes()
                manifest = (folder / "package.json").read_bytes()
                if json.loads(manifest)["dependencies"] != dependencies(case, version, peer):
                    raise ValueError("Unexpected fixture dependencies")
                for filename in ("package.json", "package-lock.json"):
                    shutil.copyfile(folder / filename, work / filename)
                for item in (ROOT / "app").iterdir():
                    shutil.copyfile(item, work / item.name)
                shutil.copyfile(ROOT / "app-check.cjs", work / "app-check.cjs")
                install = checked([npm, "ci", *flags], work)
                for package, expected in dependencies(case, version, peer).items():
                    actual = json.loads((work / "node_modules" / package / "package.json").read_bytes())["version"]
                    if actual != expected:
                        raise ValueError(f"{package}: {actual} != {expected}")
                behavior = checked([node, "app-check.cjs", case["package"]], work)
                report["profiles"][key] = {"lockSha256": digest(lock), "manifestSha256": digest(manifest),
                                           "install": install, "appCheck": behavior}
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            held = dependencies(case, case["target"], case["held"])
            manifest = {"name": "deploom-peer-fixture", "version": "1.0.0", "private": True, "dependencies": held}
            (work / "package.json").write_text(json.dumps(manifest), encoding="utf-8")
            before = profile(case, case["source"], case["held"])
            after = profile(case, case["target"], case["repaired"])
            # Start with the actual baseline lock, preserving the held owner's declared version.
            shutil.copyfile(before / "package-lock.json", work / "package-lock.json")
            code, output, negative = execute([npm, "install", "--package-lock-only", *flags], work)
            text = output.decode(errors="replace")
            required = ["ERESOLVE", case["package"] + "@" + case["target"], case["peer"] + "@" + case["held"]]
            if code == 0 or not all(marker in text for marker in required):
                raise RuntimeError(f"{case['id']}: missing expected peer refusal: {text[-2000:]}")
            negative["observed"] = required
            report["cases"][case["id"]] = {"baseline": before.relative_to(ROOT).as_posix(), "held": negative,
                                            "repair": after.relative_to(ROOT).as_posix()}
        args.result.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(case["id"], "PASS", flush=True)
    if len(report["cases"]) != len(CASES) or len(set(c["id"] for c in CASES)) != 20:
        raise ValueError("Incomplete set of reviewed cases")


if __name__ == "__main__":
    main()
