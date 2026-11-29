"""Derive a thin selector and platform packages from verified, unchanged offline archives."""
from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager
import gzip
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import tarfile

ROOT = Path(__file__).resolve().parents[2]
TARGETS = ("win32-x64", "linux-x64", "linux-arm64", "darwin-arm64")
ARCHIVE_LIMIT = 256 * 1024 * 1024
PAYLOAD_LIMIT = 512 * 1024 * 1024


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def sha(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm)


def identity(path):
    return {"file": path.name, "bytes": path.stat().st_size, "sha256": sha(path).hexdigest(),
            "integrity": "sha512-" + base64.b64encode(sha(path, "sha512").digest()).decode()}


@contextmanager
def package(path):
    with path.open("xb") as stream, gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as compressed:
        with tarfile.open(mode="w|", fileobj=compressed, format=tarfile.PAX_FORMAT) as tar:
            yield tar


def add(tar, name, data, *, mode=0o644):
    member = tarfile.TarInfo("package/" + name)
    member.size = len(data)
    member.mode = mode
    tar.addfile(member, io.BytesIO(data))


def native(source, expected, out, target, version):
    platform, arch = target.split("-")
    name = "@levencode/deploom-" + target
    destination = out / (name.replace("@", "").replace("/", "-") + "-" + version + ".tgz")
    pin_file = "runtime-manifest.json" if platform == "win32" else "posix-offline.json"
    covered = {}
    entries = set()
    total = 0
    with source.open("rb") as stream:
        blob = stream.read(ARCHIVE_LIMIT + 1)
    if not 0 < len(blob) <= ARCHIVE_LIMIT or hashlib.sha256(blob).hexdigest() != expected:
        raise ValueError("native input bytes changed before derivation")
    original = {"file": source.name, "bytes": len(blob), "sha256": expected,
                "integrity": "sha512-" + base64.b64encode(hashlib.sha512(blob).digest()).decode()}
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r|gz") as previous, package(destination) as candidate:
        for member in previous:
            filepath = PurePosixPath(member.name)
            if (not member.isfile() or len(filepath.parts) < 2 or filepath.parts[0] != "package"
                    or ".." in filepath.parts or "\\" in member.name or ":" in member.name
                    or member.name in entries or len(entries) > 25_000):
                raise ValueError("unexpected offline archive member")
            entries.add(member.name)
            total += member.size
            if total > PAYLOAD_LIMIT:
                raise ValueError("offline archive expanded size exceeded")
            relative = "/".join(filepath.parts[1:])
            raw = previous.extractfile(member)
            if relative == "package.json" or relative.startswith("bin/") or relative == pin_file:
                if not 0 < member.size <= 8 * 1024 * 1024:
                    raise ValueError("unexpected platform entry size")
                data = raw.read()
                if relative == "package.json":
                    manifest = json.loads(data)
                    if (manifest["name"] != "@levencode/deploom" or manifest["version"] != version
                            or platform not in manifest["os"] or arch not in manifest["cpu"]):
                        raise ValueError("source package identity differs")
                    manifest.update(name=name, os=[platform], cpu=[arch])
                    for field in ("bin", "scripts", "optionalDependencies", "publishConfig"):
                        manifest.pop(field, None)
                    data = canonical(manifest)
                else:
                    covered[relative] = hashlib.sha256(data).hexdigest()
                add(candidate, relative, data, mode=member.mode)
            else:
                normalized = tarfile.TarInfo(member.name)
                normalized.size, normalized.mode = member.size, member.mode
                candidate.addfile(normalized, raw)
    if {"bin/deploom.cjs", pin_file}.difference(covered) or "package/package.json" not in entries:
        raise ValueError("offline artifact missing required package files")
    return {"package": name, "files": covered, "artifact": identity(destination), "source": original}


def derive(out, inputs, version):
    if not re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+(?:-[a-z0-9.]+)?", version) or set(inputs) != set(TARGETS):
        raise ValueError("invalid version or incomplete platform artifacts")
    # Qualify all source bytes before creating any derived package.
    for spec in inputs.values():
        path = Path(spec["path"])
        if (not path.is_file() or not 0 < path.stat().st_size <= ARCHIVE_LIMIT
                or sha(path).hexdigest() != spec["sha256"]):
            raise ValueError("native input does not match qualified archive bytes")
    out.mkdir()
    pins = {target: native(Path(inputs[target]["path"]), inputs[target]["sha256"], out, target, version) for target in TARGETS}
    original = json.loads((ROOT / "package.json").read_bytes())
    selector = {key: original[key] for key in ("name", "description", "license", "repository", "engines", "type")}
    selector.update(version=version, bin={"deploom": "bin/select-platform.cjs"},
                    optionalDependencies={row["package"]: version for row in pins.values()})
    path = out / ("levencode-deploom-selector-" + version + ".tgz")
    with package(path) as tar:
        add(tar, "package.json", canonical(selector))
        add(tar, "platform-pins.json", canonical(pins))
        add(tar, "bin/select-platform.cjs", (ROOT / "bin/select-platform.cjs").read_bytes(), mode=0o755)
        add(tar, "LICENSE", (ROOT / "LICENSE").read_bytes())
    result = {"version": version, "selector": identity(path), "platforms": pins, "scope": "STAGING_ONLY"}
    (out / "manifest.json").write_bytes(canonical(result))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("version")
    args = parser.parse_args()
    print(json.dumps(derive(args.out, json.loads(args.inputs.read_bytes()), args.version)))
