"""Replay an unchanged application check across the baseline, held peer and repair."""
import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

from profiles import CASES, ROOT, dependencies, profile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def execute(argv, work, *, stdin=None):
    result = subprocess.run(argv, cwd=work, input=stdin, capture_output=True, timeout=180)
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


def install_profile(folder, work, npm, flags, exact_versions):
    lock = (folder / "package-lock.json").read_bytes()
    manifest = (folder / "package.json").read_bytes()
    if json.loads(manifest)["dependencies"] != exact_versions:
        raise ValueError(f"{folder.name}: unexpected fixture dependencies")
    for filename in ("package.json", "package-lock.json"):
        shutil.copyfile(folder / filename, work / filename)
    for item in (ROOT / "app").iterdir():
        shutil.copyfile(item, work / item.name)
    shutil.copyfile(ROOT / "check.cjs", work / "check.cjs")
    install = checked([npm, "ci", *flags], work)
    if (work / "package-lock.json").read_bytes() != lock:
        raise ValueError(f"{folder.name}: frozen lock changed")
    for package, expected in exact_versions.items():
        actual = json.loads((work / "node_modules" / package / "package.json").read_bytes())["version"]
        if actual != expected:
            raise ValueError(f"{folder.name}: {package} {actual} != {expected}")
    return {"lockSha256": digest(lock), "manifestSha256": digest(manifest), "install": install}


def vite_runner_control(node, npm, flags):
    # Isolate the additional Vite incompatibility with the peer already aligned.
    folder = ROOT / "controls" / "vitest4-vite7"
    pins = {"@vitest/coverage-v8": "4.0.0", "vitest": "4.0.0"}
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        receipt = install_profile(folder, work, npm, flags, pins)
        vite = json.loads((work / "node_modules/vite/package.json").read_bytes())["version"]
        if vite != "7.3.8":
            raise ValueError("Vite 7 control version changed")
        code, output, check = execute([node, "check.cjs", "@vitest/coverage-v8"], work)
        observed = ["Cannot read properties of undefined (reading 'startsWith')", "resolveCoverageProviderModule"]
        if code != 1 or not all(value.encode() in output for value in observed):
            raise RuntimeError(output.decode(errors="replace")[-3000:])
        check["observed"] = observed
        return {**receipt, "appCheck": check}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", required=True, type=Path)
    args = parser.parse_args()
    npm, node = shutil.which("npm.cmd" if platform.system() == "Windows" else "npm"), shutil.which("node")
    flags = ["--strict-peer-deps", "--ignore-scripts", "--no-audit", "--no-fund", "--color=false",
             "--registry=https://registry.npmjs.org/"]
    if not npm or not node:
        raise RuntimeError("Node and npm required")
    versions = [subprocess.check_output([tool, "--version"], text=True).strip() for tool in (node, npm)]
    if versions != ["v24.18.0", "11.16.0"]:
        raise ValueError(f"Toolchain differs: {versions}")
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    inputs = [ROOT / "check.cjs", ROOT / "check.test.cjs", ROOT / "cases.json", ROOT / "profiles.py",
              Path(__file__).resolve(), *sorted((ROOT / "app").iterdir())]
    report = {"source": source, "node": versions[0], "npm": versions[1],
              "platform": platform.system(), "arch": platform.machine(),
              "checkInputs": {str(p.relative_to(ROOT).as_posix()): digest(p.read_bytes()) for p in inputs},
              "profiles": {}, "cases": {}, "failures": {},
              "controls": {"vitest4-vite7": vite_runner_control(node, npm, flags)}}
    # Run each identical locked application profile once. Both arms refer to its complete receipt.
    for case in CASES:
        try:
            for version, peer in ((case["source"], case["held"]), (case["target"], case["repaired"])):
                folder = profile(case, version, peer)
                key = folder.relative_to(ROOT).as_posix()
                if key in report["profiles"]:
                    continue
                with tempfile.TemporaryDirectory() as temp:
                    work = Path(temp)
                    pins = dependencies(case, version, peer)
                    receipt = install_profile(folder, work, npm, flags, pins)
                    receipt["appCheck"] = checked([node, "check.cjs", case["package"]], work)
                    report["profiles"][key] = receipt
            with tempfile.TemporaryDirectory() as temp:
                work = Path(temp)
                before = profile(case, case["source"], case["held"])
                after = profile(case, case["target"], case["repaired"])
                manifest = json.loads((before / "package.json").read_bytes())
                manifest["dependencies"][case["package"]] = case["target"]
                (work / "package.json").write_text(json.dumps(manifest), encoding="utf-8")
                # Change only the target pin and start from the frozen baseline lock.
                shutil.copyfile(before / "package-lock.json", work / "package-lock.json")
                code, output, negative = execute([npm, "install", "--package-lock-only", *flags], work)
                verify = [node, str(ROOT / "check.cjs"), "--held", str(code), case["package"],
                          case["target"], case["peer"], case["held"]]
                verdict, diagnostic, _ = execute(verify, work, stdin=output)
                if verdict:
                    raise RuntimeError(f"{case['id']}: {diagnostic.decode(errors='replace')[-2000:]}\n"
                                       f"{output.decode(errors='replace')[-2000:]}")
                if (work / "package-lock.json").read_bytes() != (before / "package-lock.json").read_bytes():
                    raise ValueError(f"{case['id']}: held failure rewrote the baseline lock")
                negative["observed"] = json.loads(diagnostic)
                report["cases"][case["id"]] = {"baseline": before.relative_to(ROOT).as_posix(), "held": negative,
                                                "repair": after.relative_to(ROOT).as_posix()}
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            report["failures"][case["id"]] = str(error)
            print(case["id"], "FAIL", error, flush=True)
        else:
            print(case["id"], "PASS", flush=True)
        args.result.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if len(report["cases"]) != 20 or report["failures"] or len(set(c["id"] for c in CASES)) != 20:
        raise ValueError("Incomplete set of reviewed cases")


if __name__ == "__main__":
    main()
