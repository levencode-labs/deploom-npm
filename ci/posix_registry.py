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


def _older(candidate, version):
    return (isinstance(candidate, str) and re.fullmatch(STABLE, candidate)
            and tuple(map(int, candidate.split("."))) < tuple(map(int, version.split("."))))


def _available(work, spec, version, integrity):
    if spec == PACKAGE:
        raw = _npm(work, "view", PACKAGE + "@latest", "version", "--json")
        if raw is None:
            return False
        latest = json.loads(raw)
        if latest != version:
            if _older(latest, version):
                return False
            raise ValueError(f"Unexpected npm latest {latest!r}, expected {version}")

    # npm view and npm exec can see different metadata during propagation.
    # Resolve the same spec as the clean install before accepting any bytes.
    if _npm(work, "pack", spec, "--quiet") is None:
        return False
    archive, = work.glob("*.tgz")
    if archive.name != f"levencode-deploom-{version}.tgz":
        match = re.fullmatch(rf"levencode-deploom-({STABLE})\.tgz", archive.name)
        if spec == PACKAGE and match and _older(match[1], version):
            return False
        raise ValueError("Expected the exact published DepLoom archive")
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha512").digest()
    if "sha512-" + base64.b64encode(digest).decode() != integrity:
        raise ValueError("Registry archive differs from the scanned package")
    return True


def wait_for_registry(version, integrity, *, exact=False):
    if not re.fullmatch(STABLE + r"(?:-[0-9A-Za-z.-]+)?", version):
        raise ValueError("Expected an exact npm version")
    if not integrity or not re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", integrity):
        raise ValueError("Missing or invalid scanned SHA-512")
    spec = f"{PACKAGE}@{version}" if exact or "-" in version else PACKAGE
    start = time.monotonic()
    for attempt in range(1, 42):
        with tempfile.TemporaryDirectory() as work:
            if _available(Path(work), spec, version, integrity):
                print(f"Verified npm {version} in {time.monotonic() - start:.1f}s ({attempt} attempts)", flush=True)
                return spec
        if attempt == 41 or time.monotonic() - start >= 1200:
            raise RuntimeError(f"npm {version} still unavailable after {attempt} attempts")
        print(f"Waiting for npm {version} (attempt {attempt})", flush=True)
        time.sleep(30)
