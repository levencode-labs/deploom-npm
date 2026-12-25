"""Wait for the scanned npm archive without warming the installation profile."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

PACKAGE = "@levencode/deploom"
STABLE = r"[0-9]+\.[0-9]+\.[0-9]+"


def _npm(work, *args):
    result = subprocess.run(
        ["npm", *args, "--registry=https://registry.npmjs.org/", "--cache", str(work / "cache"),
         "--prefer-online", "--ignore-scripts", "--fetch-retries=0", "--no-update-notifier"],
        cwd=work, capture_output=True, text=True, timeout=120)
    if result.returncode:
        if re.search(r"^npm (?:error|ERR!) code (?:ETARGET|E404)$", result.stderr, re.MULTILINE):
            return None
        raise RuntimeError(f"npm {args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def _available(work, version, integrity):
    if "-" not in version:
        raw = _npm(work, "view", PACKAGE + "@latest", "version", "--json")
        if raw is None:
            return False
        latest = json.loads(raw)
        if latest != version:
            if (isinstance(latest, str) and re.fullmatch(STABLE, latest)
                    and tuple(map(int, latest.split("."))) < tuple(map(int, version.split(".")))):
                return False
            raise ValueError(f"Unexpected npm latest {latest!r}, expected {version}")

    if _npm(work, "pack", f"{PACKAGE}@{version}", "--quiet") is None:
        return False
    archive = work / f"levencode-deploom-{version}.tgz"
    if list(work.glob("*.tgz")) != [archive]:
        raise ValueError("Expected the exact published DepLoom archive")
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha512").digest()
    if "sha512-" + base64.b64encode(digest).decode() != integrity:
        raise ValueError("Registry archive differs from the scanned package")
    return True


def wait_for_registry(version, integrity):
    if not re.fullmatch(STABLE + r"(?:-[0-9A-Za-z.-]+)?", version):
        raise ValueError("Expected an exact npm version")
    if not integrity or not re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", integrity):
        raise ValueError("Missing or invalid scanned SHA-512")
    start = time.monotonic()
    for attempt in range(1, 42):
        with tempfile.TemporaryDirectory() as work:
            if _available(Path(work), version, integrity):
                print(f"Verified npm {version} in {time.monotonic() - start:.1f}s ({attempt} attempts)", flush=True)
                return
        if attempt == 41 or time.monotonic() - start >= 1200:
            raise RuntimeError(f"npm {version} still unavailable after {attempt} attempts")
        print(f"Waiting for npm {version} (attempt {attempt})", flush=True)
        time.sleep(30)
