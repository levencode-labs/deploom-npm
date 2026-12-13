"""Run the held-renderer negative and aligned positive on the five profiles."""
from pathlib import Path
import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import tempfile

from replay import PROFILE, ROOT, run, sha256

SCRIPT = """
const {createElement, version} = require('react');
try {
  const {renderToStaticMarkup} = require('react-dom/server');
  const markup = renderToStaticMarkup(createElement('i', null, 'ok'));
  if (markup !== '<i>ok</i>') throw Error('SSR output mismatch');
  console.log('aligned SSR ' + version);
} catch (error) {
  if (!/Incompatible React versions/.test(error.message)) throw error;
  console.log('incompatible renderer ' + version);
}
"""
EXPECTED = {"npm":"ERESOLVE","pnpm":"ERR_PNPM_PEER_DEP_ISSUES",
            "yarn-classic":"incorrect peer dependency","yarn-berry":"YN0060","yarn-pnp":"YN0060"}


def matrix(profile, output):
    executable, command, options = PROFILE[profile]
    manager = shutil.which(executable) or shutil.which(command)
    if not manager or not Path(manager).is_absolute():
        raise ValueError(f'Missing executable {executable} on PATH')
    env = dict(os.environ, YARN_ENABLE_TELEMETRY="0", YARN_ENABLE_HARDENED_MODE="0",
               YARN_NETWORK_CONCURRENCY="4")
    source = ROOT.parent / (ROOT.name + "-" + profile)
    pin = json.loads((source / "selection.json").read_text())["manager"]
    observations = []
    for arm, react in [("held","19.3.0"), ("aligned","19.3.1")]:
        retained = (output or (ROOT / "peers")) / profile / arm
        manifest = {"name":"renderer-peer", "version":"1.0.0", "private":True,
                    "packageManager":pin,"dependencies":{"react":react,"react-dom":"19.3.1"}}
        with tempfile.TemporaryDirectory(prefix="deploom-peer-") as directory:
            cwd = Path(directory)
            if output:
                (cwd / "package.json").write_text(json.dumps(manifest, indent=2)+"\n")
                if command == "yarn" and profile != "yarn-classic":
                    shutil.copyfile(source / "after" / ".yarnrc.yml", cwd / ".yarnrc.yml")
            elif profile == "pnpm" and arm == "held":
                # This failed initial resolution still writes a lockfile. Recreate
                # the failure with no lock, then separately exercise that lock.
                shutil.copyfile(retained / "package.json", cwd / "package.json")
            else:
                shutil.copytree(retained, cwd, dirs_exist_ok=True)
            if json.loads((cwd / "package.json").read_text()) != manifest:
                raise ValueError("Mismatched manifest")
            node = run(["node", "-p", "process.versions.node+'/'+process.platform+'/'+process.arch"], cwd, env).strip()
            if node != "24.24.0/linux/x64":
                raise ValueError(node)
            if command + "@" + run([manager, "--version"], cwd, env).strip() != pin:
                raise ValueError("Unexpected manager")
            strict_failure = arm == "held" and profile in {"npm","pnpm"}
            args = list(options)
            if output or strict_failure:
                if command == "npm":
                    args[0] = "install"
                args = [arg for arg in args if arg not in ("--frozen-lockfile", "--immutable")]
            result = subprocess.run([manager, *args], cwd=cwd, env=env, text=True, timeout=240,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            log = result.stdout + "\n" + result.stderr
            if (result.returncode != 0) != strict_failure or (EXPECTED[profile] in log) != (arm == "held"):
                raise ValueError(f"{profile} {arm} unexpected installer result {result.returncode}: {log[-1400:]}")
            status = "not installed"
            if not strict_failure:
                # Confirm a frozen clean installation separately after acquisition.
                node_args = ["--require","./.pnp.cjs"] if profile=="yarn-pnp" else []
                status = run(["node", *node_args, "-e", SCRIPT], cwd, env).strip()
                if status != ("incompatible renderer 19.3.0" if arm=="held" else "aligned SSR 19.3.1"):
                    raise ValueError(f"{profile} {arm} {status}")
            files = {}
            for name in ("package.json", ".yarnrc.yml", "package-lock.json", "yarn.lock", "pnpm-lock.yaml"):
                if not (cwd / name).is_file():
                    continue
                if output:
                    retained.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(cwd / name, retained / name)
                if sha256(cwd / name) != sha256(retained / name):
                    raise ValueError("Input mutated")
                files[name] = sha256(cwd / name)
            observations.append(dict(arm=arm, profile=profile, manager=pin, node=node, installerExit=result.returncode,
                                     diagnostic=EXPECTED[profile] if arm=="held" else None, ssr=status, files=files))
            print(profile, arm, result.returncode, status, flush=True)
    return observations


def frozen_pnpm_replay(directory):
    """A frozen install can consume the lock left by a failed peer check."""
    source = directory / "pnpm" / "held"
    manager, _, options = PROFILE["pnpm"]
    with tempfile.TemporaryDirectory(prefix="deploom-frozen-held-") as tmp:
        cwd = Path(tmp)
        shutil.copytree(source, cwd, dirs_exist_ok=True)
        env = os.environ.copy()
        if run([manager, "--version"], cwd, env).strip() != "10.26.1":
            raise ValueError("Unexpected pnpm")
        run([manager, *options], cwd, env)
        status = run(["node", "-e", SCRIPT], cwd, env).strip()
        digest = sha256(source / "pnpm-lock.yaml")
        if status != "incompatible renderer 19.3.0" or sha256(cwd / "pnpm-lock.yaml") != digest:
            raise ValueError("Frozen held-peer behavior changed")
        return dict(arm="held-frozen", profile="pnpm", manager="pnpm@10.26.1",
                    installerExit=0, ssr=status, install=["pnpm", *options], lockSha256=digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--acquire", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        work = [pool.submit(matrix, profile, args.acquire) for profile in PROFILE]
        rows = [row for job in work for row in job.result()]
    rows.append(frozen_pnpm_replay(args.acquire or ROOT / "peers"))
    if args.acquire:
        (args.acquire / "summary.json").write_text(json.dumps(rows, indent=2)+"\n")
    elif rows != json.loads((ROOT / "peers" / "summary.json").read_text()):
        raise RuntimeError("Unexpected peer matrix results")
