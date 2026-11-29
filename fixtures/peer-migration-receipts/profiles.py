"""Create the pinned manifests for the 20 reviewed npm peer transitions."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CASES = json.loads((ROOT / "cases.json").read_bytes())


def dependencies(case, version, peer):
    packages = {case["package"]: version, case["peer"]: peer}
    if case["package"] == "react-dropzone":
        packages["react-dom"] = peer
    if case["package"] == "@vitest/coverage-v8" and version == "4.0.0":
        # Vitest 4.0.0 predates Vite 7's getBuiltins runner transport.
        packages["vite"] = "6.4.6"
    return packages


def profile(case, version, peer):
    folder = case["package"].replace("@", "").replace("/", "-")
    return ROOT / "locks" / folder / f"{version}-peer-{peer}"


def manifests():
    result = {}
    for case in CASES:
        for version, peer in ((case["source"], case["held"]), (case["target"], case["repaired"])):
            path = profile(case, version, peer)
            manifest = {"name": "deploom-peer-fixture", "version": "1.0.0", "private": True,
                        "dependencies": dependencies(case, version, peer)}
            if path in result and result[path] != manifest:
                raise ValueError(f"Conflicting profile {path.name}")
            result[path] = manifest
    return result


if __name__ == "__main__":
    for path, manifest in manifests().items():
        data = (json.dumps(manifest, indent=2) + "\n").encode()
        path.mkdir(parents=True, exist_ok=True)
        target = path / "package.json"
        if target.exists():
            if target.read_bytes() != data:
                raise ValueError(f"Manifest changed: {target}")
        else:
            target.write_bytes(data)
