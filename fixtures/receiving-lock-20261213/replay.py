"""Install both immutable arms, validate exact dependencies and replay behavior."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
PUBLIC = "https://registry.npmjs.org/"
PROFILE = {
    "npm": ("npm", "npm", ["ci", "--strict-peer-deps", "--ignore-scripts",
                                "--no-audit", "--no-fund", "--registry=" + PUBLIC]),
    "pnpm": ("pnpm", "pnpm", ["install", "--ignore-scripts", "--strict-peer-dependencies",
                                  "--config.auto-install-peers=false", "--frozen-lockfile", "--registry=" + PUBLIC]),
    "yarn-classic": ("yarn-classic", "yarn", ["install", "--frozen-lockfile", "--ignore-scripts",
                                         "--non-interactive", "--registry", PUBLIC]),
    "yarn-berry": ("yarn-berry", "yarn", ["install", "--immutable"]),
    "yarn-pnp": ("yarn-berry", "yarn", ["install", "--immutable"]),
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args, cwd, env):
    child = subprocess.run(args, cwd=cwd, env=env, text=True, timeout=540,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if child.returncode != 0:
        raise RuntimeError(f"{Path(args[0]).name} exited {child.returncode}\n"
                           + child.stdout[-2000:] + child.stderr[-2000:])
    return child.stdout


def replay(profile):
    executable, command, options = PROFILE[profile]
    manager = shutil.which(executable) or shutil.which(command)
    if not manager or not Path(manager).is_absolute():
        raise ValueError(f'Missing executable {executable} on PATH')
    env = dict(os.environ, YARN_ENABLE_TELEMETRY="0", YARN_ENABLE_HARDENED_MODE="0",
               YARN_NETWORK_CONCURRENCY="6")
    source = ROOT.parent / (ROOT.name + "-" + profile)
    selection = json.loads((source / "selection.json").read_text())
    files = {p.relative_to(source).as_posix(): sha256(p) for p in sorted(source.rglob("*"))
             if p.is_file() and p.name not in {"evidence.json", "receipt.json"}}
    with tempfile.TemporaryDirectory(prefix="deploom-lock-") as folder:
        work = Path(folder)
        for name in files:
            dst = work / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, dst)
        node = json.loads(run(["node", "-p",
                               "JSON.stringify([process.versions.node,process.platform,process.arch])"],
                              work, env))
        if node != ["24.24.0", "linux", "x64"]:
            raise RuntimeError(f"Unexpected node environment {node}")
        versions = []
        warnings = {}
        for arm in ("before", "after"):
            cwd = work / arm
            version = run([manager, "--version"], cwd, env).strip()
            if command + "@" + version != selection["manager"]:
                raise RuntimeError(f"Unexpected {command} version {version}")
            versions.append(version)
            output = run([manager, *options], cwd, env)
            if profile in ("yarn-berry", "yarn-pnp"):
                report = run([manager, "explain", "peer-requirements"], cwd, env)
                warnings[arm] = [line.split("✘ ", 1)[1] for line in report.splitlines() if "✘ " in line]
                if "YN0086" in output and not warnings[arm]:
                    raise RuntimeError("Unexplained unmet Berry peer")
            print(profile, arm, "installed", flush=True)
        observations = [json.loads(line) for line in run(["node", "check.cjs"], work, env).splitlines()]
        if [entry["arm"] for entry in observations] != ["before", "after"]:
            raise RuntimeError("Missing execution evidence")
        if files != {name: sha256(work / name) for name in files}:
            raise RuntimeError("An input changed during replay")
        for pkg, review in json.loads((work / "review.json").read_text()).items():
            if not all(review["contains"] in entry["checks"] for entry in observations):
                raise RuntimeError(f"Missing observation for {pkg}")
        return dict(profile=profile, manager=command + "@" + versions[0], node=node,
                    install=[command, *options], inputs=files, lockMutation=False,
                    unmetPeerReports=warnings, observations=observations)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--profile", action="append", choices=PROFILE)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--jobs", type=int, default=2)
    args = cli.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(replay, name): name for name in args.profile or PROFILE}
        for task in concurrent.futures.as_completed(futures):
            name = futures[task]
            try:
                result = task.result()
                if args.output:
                    (args.output / (name + ".json")).write_text(json.dumps(result, indent=2) + "\n")
                else:
                    expected = json.loads((ROOT.parent / (ROOT.name + "-" + name) / "receipt.json").read_text())
                    if expected != result:
                        raise RuntimeError("Replay differs from the recorded receipt")
                print(name, "verified", flush=True)
            except Exception as exc:
                print(name, "failed", exc, flush=True)
                errors.append(name)
    if errors:
        raise SystemExit("Failed profiles: " + ", ".join(errors))
