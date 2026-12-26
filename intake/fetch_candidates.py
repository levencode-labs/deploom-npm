"""Fetch the fixed npm candidate sample into a new, unsigned artifact directory."""

import base64
import hashlib
import http.client
import json
import re
import sys
import time
from pathlib import Path

PACKAGES = ("react", "react-dom", "vite", "eslint", "typescript", "webpack", "stylelint")
REGISTRY = "registry.npmjs.org"
PACKUMENT_LIMIT = 32_000_000
TARBALL_LIMIT = 16_000_000
TIMEOUT = 15
STABLE_VERSION = re.compile(r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}")
SHA512_SRI = re.compile(r"sha512-[A-Za-z0-9+/]{86}==")


class FetchError(Exception):
    """Expected package-level failure with a public reason code."""


def read_registry(path, limit, accept):
    deadline = time.monotonic() + TIMEOUT
    connection = http.client.HTTPSConnection(REGISTRY, timeout=TIMEOUT)
    try:
        connection.request("GET", path, headers={"Accept": accept, "Accept-Encoding": "identity"})
        with connection.getresponse() as response:
            if response.status != 200:
                raise FetchError(f"HTTP_{response.status}")
            if response.getheader("Content-Encoding", "identity") != "identity":
                raise FetchError("CONTENT_ENCODING")
            expected = response.length
            if expected is not None and expected > limit:
                raise FetchError("SIZE_LIMIT")
            body = bytearray()
            while True:
                chunk = response.read1(min(65536, limit + 1 - len(body)))
                if time.monotonic() >= deadline:
                    raise FetchError("TIMEOUT")
                if not chunk:
                    break
                body.extend(chunk)
                if len(body) > limit:
                    raise FetchError("SIZE_LIMIT")
            if expected is not None and len(body) != expected:
                raise FetchError("INCOMPLETE_RESPONSE")
            return bytes(body)
    except TimeoutError:
        raise FetchError("TIMEOUT") from None
    except (OSError, http.client.HTTPException):
        raise FetchError("NETWORK") from None
    finally:
        connection.close()


def reject_constant(_):
    raise ValueError("Invalid JSON constant")


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def version_key(version):
    if isinstance(version, str) and len(version) <= 256 and STABLE_VERSION.fullmatch(version):
        return tuple(map(int, version.split(".")))
    return None


def read_packument(name, read):
    raw = read(f"/{name}", PACKUMENT_LIMIT, "application/json")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys, parse_constant=reject_constant)
        if data["name"] != name or not isinstance(data["versions"], dict):
            raise ValueError("Wrong package identity or versions")
        latest = data["dist-tags"]["latest"]
    except (KeyError, ValueError, TypeError, RecursionError):
        raise FetchError("INVALID_PACKUMENT") from None

    versions = data["versions"]
    after = version_key(latest)
    if after is None or latest not in versions:
        raise FetchError("INVALID_LATEST")

    previous = None
    for version in versions:
        key = version_key(version)
        if key and key[0] == after[0] - 1 and (previous is None or key > previous[0]):
            previous = key, version
    if previous is None:
        raise FetchError("NO_PREVIOUS_MAJOR")
    return raw, versions, previous[1], latest


def read_tarball(name, version, release, read):
    if not isinstance(release, dict) or (release.get("name"), release.get("version")) != (name, version):
        raise FetchError("RELEASE_IDENTITY")
    dist = release.get("dist")
    path = f"/{name}/-/{name}-{version}.tgz"
    if not isinstance(dist, dict) or dist.get("tarball") != f"https://{REGISTRY}{path}":
        raise FetchError("TARBALL_URL")
    integrity = dist.get("integrity")
    if not isinstance(integrity, str) or not SHA512_SRI.fullmatch(integrity):
        raise FetchError("INVALID_SRI")

    raw = read(path, TARBALL_LIMIT, "application/octet-stream")
    actual = "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode("ascii")
    if actual != integrity:
        raise FetchError("SRI_MISMATCH")
    return raw


def write_new(path, raw):
    with path.open("xb") as file:
        file.write(raw)


def fetch_candidates(outdir, read):
    outdir.mkdir()
    packages = {}
    fetched_at = int(time.time())
    for name in PACKAGES:
        try:
            raw, versions, before, after = read_packument(name, read)
            before_archive = read_tarball(name, before, versions[before], read)
            after_archive = read_tarball(name, after, versions[after], read)
        except FetchError as error:
            packages[name] = {"error": str(error)}
            continue

        folder = outdir / name
        folder.mkdir()
        write_new(folder / "packument.json", raw)
        write_new(folder / "before.tgz", before_archive)
        write_new(folder / "after.tgz", after_archive)
        packages[name] = {"from": before, "to": after}

    index = {"schema": 1, "fetchedAt": fetched_at, "packages": packages}
    pending = outdir / "index.tmp"
    write_new(pending, (json.dumps(index, indent=2) + "\n").encode("ascii"))
    if json.loads(pending.read_bytes()) != index:
        raise OSError("Index readback failed")
    pending.rename(outdir / "index.json")
    return packages


def main():
    if len(sys.argv) != 2:
        print("Usage: fetch_candidates.py OUTDIR", file=sys.stderr)
        return 2
    try:
        packages = fetch_candidates(Path(sys.argv[1]), read_registry)
    except (OSError, ValueError):
        print("FATAL_OUTPUT", file=sys.stderr)
        return 1
    fetched = sum("from" in result for result in packages.values())
    print(f"Packages fetched: {fetched}/{len(PACKAGES)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
