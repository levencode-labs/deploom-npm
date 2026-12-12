"""Exercise real archive setup, interruption, upgrade, rollback, and launcher policies."""
from __future__ import annotations

import argparse
import asyncio
import errno
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit

KNOWLEDGE_PROBE = __name__ == '__main__' and len(sys.argv) == 3 and sys.argv[1] in {'knowledge', 'private'}
# The installed knowledge probe runs with -I and has no host staging modules.
if not KNOWLEDGE_PROBE:
    from stage import (
        CORE_HEAD as EXPECTED_CORE,
        MCP_VERSION as CANDIDATE_MCP,
        NPM_VERSION as CANDIDATE,
        PREVIOUS, PREVIOUS_ARCHIVES, PREVIOUS_CORE, charge,
    )

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = os.name == "nt"
NODE = Path(shutil.which("node") or "node").resolve()
NPM = NODE.parent / "node_modules/npm/bin/npm-cli.js" if WINDOWS else Path(shutil.which("npm") or "npm").resolve()
PREVIOUS_MCP = "0.2.35"


def same(given, expected, field):
    if given != expected:
        raise ValueError(f"{field}: expected {expected!r}, observed {given!r}")


def dump(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def run(args, env, cwd, expected=(0,)):
    result = subprocess.run([str(arg) for arg in args], env=env, cwd=cwd, capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=480)
    if result.returncode not in expected:
        raise RuntimeError(f"{args[0]} exit {result.returncode}: {(result.stdout + result.stderr)[-2500:]}")
    return result


def profile_env(home, proxy):
    values = {k: v for k, v in os.environ.items() if k.upper() not in {
        "NODE_OPTIONS", "NODE_PATH", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "OPENCODE_CONFIG",
        "DEPLOOM_MCP_LOCAL_CACHE_ONLY", "DEPLOOM_MCP_RECORDS_MIRROR_ONLY", "DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE",
        "DEPLOOM_MCP_PRIVATE_KNOWLEDGE_DIR", "DEPLOOM_WORKSPACE_NPM_REGISTRY"}}
    values.update({k: str(v) for k, v in {
        "HOME": home, "USERPROFILE": home, "LOCALAPPDATA": home / "local",
        "APPDATA": home / "roaming", "CODEX_HOME": home / ".codex",
        "XDG_DATA_HOME": home / "data", "XDG_CACHE_HOME": home / "cache",
        "XDG_CONFIG_HOME": home / ".config", "npm_config_cache": home / "npm-cache",
        "npm_config_userconfig": home / "npmrc", "npm_config_globalconfig": home / "global-npmrc",
        "DEPLOOM_MCP_STATE_DIR": home / "state", "DEPLOOM_MCP_RECORDS_DIR": home / "records",
        "DEPLOOM_MCP_OSV_DIR": home / "osv", "DEPLOOM_MCP_LOCAL_CACHE_ONLY": "1",
        "npm_config_offline": "true", "HTTP_PROXY": proxy, "HTTPS_PROXY": proxy,
        "ALL_PROXY": proxy, "NO_PROXY": "127.0.0.1,localhost",
    }.items()})
    return values


def base(home):
    return home / ("local" if WINDOWS else "data") / "DepLoom/public"


def inspect_active(home, version, previous=None):
    state = json.loads((base(home) / "clients/codex/active.json").read_bytes())
    same(state["version"], version, "active CLI")
    if previous:
        same(state["previous"], previous, "previous CLI")
    cwd = base(home) / "versions" / version
    return cwd / ("python.exe" if WINDOWS else "bin/python3.13")


def configure(package, home, env, action="setup", node_args=(), expected=(0,)):
    return run([NODE, *node_args, package / "bin/deploom.cjs", action, "codex"], env, home, expected)


def install(archive, prefix, home, env, version):
    run([NODE, NPM, "install", "--offline", "--prefix", prefix, "--no-audit", "--no-fund",
         "--no-package-lock", archive.resolve()], env, home)
    package = prefix / "node_modules/@levencode/deploom"
    same(json.loads((package / "package.json").read_bytes())["version"], version, "archive CLI version")
    return package


def binding(python, home, env, expected):
    code = ("import importlib.metadata,json; from deploom_mcp.distribution import release_manifest_path;"
            "m=json.loads(release_manifest_path().read_bytes());"
            "print(json.dumps([importlib.metadata.version('deploom-mcp'),m['core']['revision']]))")
    seen = json.loads(run([python, "-I", "-B", "-c", code], env, home).stdout)
    same(seen[0], expected, "installed MCP")
    if expected == CANDIDATE_MCP:
        same(seen[1], EXPECTED_CORE, "installed Core")
    if expected == PREVIOUS_MCP:
        same(seen[1], PREVIOUS_CORE, "previous installed Core")
    # Run the standard registered-server smoke on the activated version.
    run([python, "-I", "-B", ROOT / "ci/smoke_clients.py", home, "--client", "codex"], env, home)
    return seen


async def read_knowledge(launcher, *, package="react-dom", env=None):
    from mcp import ClientSession, StdioServerParameters, stdio_client

    async with asyncio.timeout(30), stdio_client(StdioServerParameters(
            command=str(NODE), args=[str(launcher)], env=dict(os.environ) if env is None else env)) as (rx, tx), ClientSession(rx, tx) as session:
        await session.initialize()
        args = {"transitions": [{"package": package, "from_version": "18.2.0",
                                 "to_version": "18.3.1", "package_manager": "npm"}]}
        result = await session.call_tool("get_shared_migration_knowledge_batch", args)
        if result.is_error:
            raise RuntimeError("knowledge lookup returned a tool error")
        payload = result.structured_content or json.loads(result.content[0].text)
        return {"status": payload["status"], "snapshotSource": payload.get("snapshotSource"),
                "results": [{k: row.get(k) for k in ("status", "snapshotSource", "snapshotSha256", "matchingCount")}
                            for row in payload.get("results", [])]}


async def private_knowledge(launcher):
    """Exercise operator opt-in through the registered client with a disposable local signer."""
    import hashlib
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    # Keep the v2 record shape from the reviewed corpus. Only the synthetic
    # private namespace and its fixture source are used by this isolated probe.
    records = json.loads((ROOT / "knowledge/v2/records.json").read_bytes())["records"]
    record, = (row for row in records if row["id"] == "align-react-renderers")
    package = "@qualification/renderer"
    source = "https://git.example.invalid/team/knowledge/-/blob/"
    record["package"] = record["evidence"]["claim"]["package"] = package
    record["evidence"]["source"] = source + "a" * 40 + "/fixtures/renderer/check.cjs"
    raw = json.dumps({"schema": 2, "records": [record]}, separators=(",", ":")).encode()
    key = Ed25519PrivateKey.generate()
    digest = hashlib.sha256(raw)
    with TemporaryDirectory(dir=Path.cwd()) as temporary:
        root = Path(temporary).resolve()
        (root / "records.json").write_bytes(raw)
        (root / "records.sig").write_bytes(key.sign(b"DepLoom private migration records v2\x00" + digest.digest()))
        settings = dict(os.environ, DEPLOOM_MCP_PRIVATE_SCOPES="@qualification",
                        DEPLOOM_MCP_RECORDS_MIRROR_ONLY="1", DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE="1",
                        DEPLOOM_MCP_LOCAL_CACHE_ONLY="1", DEPLOOM_MCP_KNOWLEDGE_DISABLED="0",
                        DEPLOOM_MCP_PRIVATE_KNOWLEDGE_DIR=str(root),
                        DEPLOOM_MCP_PRIVATE_KNOWLEDGE_SHA256=digest.hexdigest(),
                        DEPLOOM_MCP_PRIVATE_KNOWLEDGE_PUBLIC_KEY=key.public_key().public_bytes_raw().hex(),
                        DEPLOOM_MCP_PRIVATE_KNOWLEDGE_SOURCE=source)
        controls = (
            ("signed", {}, "found"),
            ("wrongDigest", {"DEPLOOM_MCP_PRIVATE_KNOWLEDGE_SHA256": "0" * 64}, "private-snapshot-unavailable"),
            ("withoutOptIn", {"DEPLOOM_MCP_RECORDS_MIRROR_ONLY": "0",
                              "DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE": "0"}, "skipped-private-scope"),
        )
        observed = {}
        for label, changes, status in controls:
            response = await read_knowledge(launcher, package=package, env={**settings, **changes})
            row, = response["results"]
            accepted = status == "found"
            same(row, {"status": status, "snapshotSource": "verified-private-local" if accepted else None,
                       "snapshotSha256": digest.hexdigest() if accepted else None,
                       "matchingCount": int(accepted)}, "private knowledge " + label)
            observed[label] = row
        return observed


def modes(package, python, home, env, report):
    launcher = base(home) / "clients/codex/launch.cjs"
    if not launcher.is_file():
        raise ValueError("registered launcher missing")
    checks = {}
    for mode in ("offline", "mirror-only"):
        report["probePhase"] = mode
        selected = dict(env)
        if mode == "mirror-only":
            selected.pop("DEPLOOM_MCP_LOCAL_CACHE_ONLY")
            selected["DEPLOOM_MCP_RECORDS_MIRROR_ONLY"] = "1"
        ms = run([python, "-I", "-B", __file__, "knowledge", launcher], selected, home)
        response = json.loads(ms.stdout)
        if mode == "mirror-only":
            allowed_sources = {"none", None}
            if (response["snapshotSource"] not in allowed_sources
                    or any(row["snapshotSource"] not in allowed_sources or row.get("matchingCount")
                           for row in response["results"])):
                raise ValueError("empty mirror selected unapproved data")
        checks[mode] = response
    report["installedKnowledgeModes"] = checks
    report["probePhase"] = "private-knowledge"
    private = run([python, "-I", "-B", __file__, "private", launcher], env, home)
    checks["private"] = json.loads(private.stdout)

    report["probePhase"] = "corrupt-active-state"
    active = launcher.with_name("active.json")
    before = active.read_bytes()
    try:
        modified = json.loads(before)
        modified["version"] = "invalid-active-version"
        dump(active, modified)
        attempt = run([NODE, launcher], env, home, expected=(1,))
        if "Invalid active version" not in attempt.stderr:
            raise ValueError("corrupt activation did not fail at the version guard")
    finally:
        active.write_bytes(before)
    state = json.loads(before)
    version_path = base(home) / "versions" / state["version"]
    member = version_path / ("Lib/site-packages" if WINDOWS else "lib/python3.13/site-packages") / "deploom_mcp/__init__.py"
    report["probePhase"] = "corrupt-installed-runtime"
    before = member.read_bytes()
    try:
        with member.open("ab") as stream:
            stream.write(b"\n# qualification corruption control\n")
        attempt = configure(package, home, env, expected=(1,))
        if not any(marker in attempt.stderr.lower() for marker in ("incomplete", "digest mismatch", "file changed")):
            raise ValueError("changed runtime did not fail verification")
    finally:
        member.write_bytes(before)
    report["corruption"] = {"invalidActiveVersionRejected": True, "changedInstalledBytesRejectedAtSetup": True}


def egress_boundary(mode):
    if mode == "linux-loopback-only":
        same(sorted(name for _, name in socket.if_nameindex()), ["lo"], "network namespace interfaces")
    elif mode == "macos-loopback-only":
        try:
            with socket.socket() as probe:
                probe.settimeout(1)
                probe.connect(("192.0.2.1", 9))
        except OSError as error:
            if error.errno not in (errno.EACCES, errno.EPERM):
                raise ValueError("macOS network sandbox did not deny the egress canary") from error
        else:
            raise ValueError("macOS network sandbox allowed the egress canary")


def lifecycle(previous, candidate, candidate_wheel, work, report, *, published=False):
    calls = []

    class Reject(BaseHTTPRequestHandler):
        def rejected(self):
            address = "//" + self.path if self.command == "CONNECT" else self.path
            try:
                host = urlsplit(address).hostname
            except ValueError:
                host = None
            if not host or not re.fullmatch(r"[A-Za-z0-9.:-]{1,253}", host):
                host = "UNKNOWN"
            calls.append({"phase": report.get("probePhase"), "method": self.command, "host": host})
            self.send_error(503)
        do_CONNECT = do_GET = do_POST = rejected
        def log_message(self, *args):
            pass

    monitor = ThreadingHTTPServer(("127.0.0.1", 0), Reject)
    thread = Thread(target=monitor.serve_forever, daemon=True)
    thread.start()
    try:
        home = work / "home"
        home.mkdir()
        env = profile_env(home, f"http://127.0.0.1:{monitor.server_port}")
        report["probePhase"] = "offline-install"
        same(charge(previous), PREVIOUS_ARCHIVES[previous.name], "previous published archive")
        old = install(previous, work / "previous", home, env, PREVIOUS)
        new = install(candidate, work / "candidate", home, env, CANDIDATE)
        config = home / ".codex/config.toml"
        config.parent.mkdir()
        preferences = '# qualification preferences\n[mcp_servers.example]\ncommand = "node"\n'
        config.write_text(preferences, encoding="utf-8")
        steps = report["lifecycle"] = {}
        report["probePhase"] = "previous-setup"
        configure(old, home, env)
        report["probePhase"] = "previous-launch"
        old_python = inspect_active(home, PREVIOUS)
        steps["previous"] = binding(old_python, home, env, PREVIOUS_MCP)
        original_config = config.read_bytes()
        if preferences.encode() not in original_config.replace(b"\r\n", b"\n"):
            raise ValueError("setup discarded user preferences")
        skill = home / ".agents/skills/deploom-upgrade"
        notes = skill / "local-notes.md"
        notes.write_bytes(b"retain user note")
        injector = work / "interrupt.cjs"
        injector.write_text(
            "const fs=require('node:fs'); const rename=fs.renameSync;\n"
            "fs.renameSync=function(from,to) { const result=rename.apply(this,arguments);\n"
            f"if (to === {json.dumps(str(skill))} && from.startsWith(to+'.stage-')) process.exit(86);\n"
            "return result; };\n", encoding="utf-8")
        report["probePhase"] = "interrupted-setup"
        configure(new, home, env, node_args=("--require", injector), expected=(86,))
        journal = base(home) / "clients/codex/transaction.json"
        if not journal.is_file():
            raise ValueError("interruption did not leave a transaction")
        report["probePhase"] = "recovery-launch"
        steps["recovery"] = binding(inspect_active(home, PREVIOUS), home, env, PREVIOUS_MCP)
        if journal.exists() or config.read_bytes() != original_config:
            raise ValueError("registered launch did not recover the interrupted setup")
        report["probePhase"] = "candidate-setup"
        configure(new, home, env)
        report["probePhase"] = "candidate-launch"
        new_python = inspect_active(home, CANDIDATE, PREVIOUS)
        steps["updated"] = binding(new_python, home, env, CANDIDATE_MCP)
        identity_path = work / "candidate-identity.json"
        run([new_python, "-I", "-B", Path(__file__).with_name("stage.py"), "installed",
             *(["--published"] if published else []), candidate_wheel.resolve(), identity_path], env, home)
        report["candidateRuntime"] = json.loads(identity_path.read_bytes())
        modes(new, new_python, home, env, report)
        report["probePhase"] = "rollback"
        configure(new, home, env, action="rollback")
        report["probePhase"] = "rollback-launch"
        steps["rollback"] = binding(inspect_active(home, PREVIOUS, CANDIDATE), home, env, PREVIOUS_MCP)
        same(notes.read_bytes(), b"retain user note", "user skill note")
        same(config.read_bytes(), original_config, "client preferences after rollback")
        if journal.exists():
            raise ValueError("rollback journal remained")
    finally:
        monitor.shutdown()
        monitor.server_close()
        thread.join(timeout=5)
        report["proxyObservedRequests"] = calls
    same(calls, [], "external proxy receipts")


def main():
    if KNOWLEDGE_PROBE:
        probe = private_knowledge if sys.argv[1] == "private" else read_knowledge
        print(json.dumps(asyncio.run(probe(Path(sys.argv[2])))))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--candidate-wheel", required=True, type=Path)
    parser.add_argument("--published", action="store_true", help="Require the published MCP wheel")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--egress", required=True, choices=("linux-loopback-only", "macos-loopback-only", "proxy-observed"))
    args = parser.parse_args()
    work = args.out.resolve()
    work.mkdir()
    report = {"status": "FAILED", "scope": "NONPUBLISHING_QUALIFICATION", "egressBoundary": args.egress,
              "npmInstallCIContext": os.environ.get("CI") == "true"}
    try:
        egress_boundary(args.egress)
        with TemporaryDirectory(prefix="cli-profile-", dir=work.parent) as temp:
            lifecycle(args.previous, args.candidate, args.candidate_wheel, Path(temp).resolve(), report,
                      published=args.published)
        report["status"] = "PASS"
    except Exception as error:
        report["error"] = str(error)
        raise
    finally:
        dump(work / "receipt.json", report)
        print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
