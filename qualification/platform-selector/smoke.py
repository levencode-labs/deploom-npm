"""Qualify the derived npm selector and the unchanged standalone archive on one native host."""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import platform
from shutil import copyfileobj
import statistics
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "postmerge-cli"))
import installed
from build import identity


@contextmanager
def observe_egress():
    attempts = []
    class Monitor(BaseHTTPRequestHandler):
        def deny(self):
            attempts.append(self.command)
            self.send_error(502)
        do_CONNECT = do_GET = do_POST = deny

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Monitor) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", attempts
        finally:
            server.shutdown()
            thread.join(5)

def registry_install(data, target, selector, platform_archive, home, env):
    name = "@levencode/deploom"
    version = data["version"]
    native = data["platforms"][target]["package"]
    requests = []
    packuments = {}
    tarballs = {
        "/" + data["selector"]["file"]: selector,
        "/" + data["platforms"][target]["artifact"]["file"]: platform_archive,
    }

    class Registry(BaseHTTPRequestHandler):
        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            requests.append(path)
            if path in tarballs:
                with tarballs[path].open("rb") as stream:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(tarballs[path].stat().st_size))
                    self.end_headers()
                    copyfileobj(stream, self.wfile)
            elif path in packuments:
                body = json.dumps(packuments[path]).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(404)

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Registry) as server:
        registry = f"http://127.0.0.1:{server.server_port}"
        selector_manifest = {
            "bin": {"deploom": "bin/select-platform.cjs"},
            "optionalDependencies": {row["package"]: version for row in data["platforms"].values()},
        }
        packages = [(name, data["selector"], selector_manifest)]
        for profile, row in data["platforms"].items():
            system, arch = profile.split("-")
            packages.append((row["package"], row["artifact"], {"os": [system], "cpu": [arch]}))
        for package, artifact, fields in packages:
            fields.update(name=package, version=version, dist={
                "integrity": artifact["integrity"], "tarball": f"{registry}/{artifact['file']}",
            })
            packuments["/" + package] = {"name": package, "dist-tags": {"latest": version},
                                         "versions": {version: fields}}
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            installed.run([installed.NODE, installed.NPM, "exec", "--offline=false", "--ignore-scripts",
                           "--no-audit", "--no-fund", "--fetch-retries=0", "--fetch-timeout=60000",
                           "--registry", registry, "--yes", "--package", f"{name}@{version}", "--",
                           "deploom", "setup", "codex"], env, home)
        finally:
            server.shutdown()
            thread.join(5)
    assert set(requests).issubset(packuments.keys() | tarballs.keys()), requests
    fetched = [request for request in requests if request.endswith(".tgz")]
    assert sorted(fetched) == sorted(tarballs), requests
    installations = list((home / "npm-cache/_npx").glob("*/node_modules/@levencode"))
    assert len(installations) == 1, installations
    names = sorted(p.name for p in installations[0].iterdir())
    assert names == sorted([name.split("/")[1], native.split("/")[1]]), names
    python = installed.inspect_active(home, version)
    return {"registryRequests": requests, "installedPackages": names,
            "mcpAndCore": installed.binding(python, home, env, installed.CANDIDATE_MCP)}


def setup(work, archives, env, version):
    cli = ["--offline", "--no-fund", "--no-audit", "--ignore-scripts"]
    run = lambda tail, **options: installed.run([installed.NODE, installed.NPM, *tail], env, work, **options)
    start = time.perf_counter()
    run(["install", *cli, "--no-package-lock", *archives])
    install_ms = (time.perf_counter() - start) * 1000
    start = time.perf_counter()
    run(["exec", "--offline", "--", "deploom", "setup", "codex"])
    cold_ms = (time.perf_counter() - start) * 1000
    python = installed.inspect_active(work, version)
    observed = installed.binding(python, work, env, installed.CANDIDATE_MCP)
    installed_peers = sorted(p.name for p in (work / "node_modules/@levencode").iterdir())
    start = time.perf_counter()
    run(["exec", "--offline", "--", "deploom", "setup", "codex"])
    warm_ms = (time.perf_counter() - start) * 1000
    return {"installMs": install_ms, "coldSetupMs": cold_ms, "warmSetupMs": warm_ms,
            "mcpAndCore": observed, "installedPackages": installed_peers}


def main(target, root, original, report):
    data = json.loads((root / "manifest.json").read_bytes())
    pin = data["platforms"][target]
    selector = root / data["selector"]["file"]
    platform_archive = root / pin["artifact"]["file"]
    assert identity(selector) == data["selector"]
    assert identity(platform_archive) == pin["artifact"]
    assert identity(original) == pin["source"]
    assert len(data["platforms"]) == 4
    observations = {"full": [], "selector": []}
    with observe_egress() as (proxy, attempts):
        for trial in range(3):
            for mode in (("selector", "full") if trial % 2 else ("full", "selector")):
                with TemporaryDirectory(prefix="deploom-selector-") as path:
                    home = Path(path).resolve()
                    env = installed.profile_env(home, proxy)
                    env["CI"] = "true"
                    inputs = [original] if mode == "full" else [selector, platform_archive]
                    observed = setup(home, inputs, env, data["version"])
                    names = ["deploom"] if mode == "full" else sorted(["deploom", pin["package"].split("/")[1]])
                    assert observed["installedPackages"] == names
                    observations[mode].append(observed)
        with TemporaryDirectory(prefix="deploom-selector-negative-") as path:
            home = Path(path).resolve()
            env = installed.profile_env(home, proxy)
            env["CI"] = "true"
            args = [installed.NODE, installed.NPM]
            installed.run([*args, "install", "--offline", "--ignore-scripts", "--no-audit", str(selector)], env, home)
            cli = home / "node_modules/@levencode/deploom/bin/select-platform.cjs"
            missing = installed.run([installed.NODE, cli, "setup", "codex"], env, home, expected=(1,))
            assert "platform package is missing" in missing.stderr
            assert not installed.base(home).exists()
            installed.run([*args, "install", "--offline", "--ignore-scripts", "--no-audit", str(platform_archive)], env, home)
            launcher = home / "node_modules" / pin["package"] / "bin/deploom.cjs"
            launcher.write_bytes(launcher.read_bytes() + b"\n// wrong installed bytes\n")
            corrupt = installed.run([installed.NODE, cli, "setup", "codex"], env, home, expected=(1,))
            assert "file digest mismatch" in corrupt.stderr
            assert not installed.base(home).exists()
        with TemporaryDirectory(prefix="deploom-selector-registry-") as path:
            home = Path(path).resolve()
            env = installed.profile_env(home, proxy)
            env["CI"] = "true"
            registry = registry_install(data, target, selector, platform_archive, home, env)
        assert not attempts, attempts
    elapsed = {kind: {key: statistics.median(row[key] for row in rows)
                      for key in ("installMs", "coldSetupMs", "warmSetupMs")}
               for kind, rows in observations.items()}
    value = {"status": "PASS", "profile": target, "host": platform.platform(), "runs": observations,
             "medianMs": elapsed, "loopbackRegistryInstall": registry, "proxyAttempts": [], "missingPackage": "REFUSED", "wrongBytes": "REFUSED",
             "sizesBytes": {"standalone": pin["source"]["bytes"], "selector": data["selector"]["bytes"],
                            "platform": pin["artifact"]["bytes"]}}
    report.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target")
    parser.add_argument("derived", type=Path)
    parser.add_argument("original", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    main(args.target, args.derived.resolve(), args.original.resolve(), args.report)
