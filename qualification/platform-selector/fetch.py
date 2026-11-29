"""Read the four accepted offline archives from a fixed successful qualification run."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen
from zipfile import ZipFile

RUN = 46302362732
HEAD = "1bfff0bf4ba1a3729cd4936a6df636fe3aa70f1e"
API = "https://api.github.com/repos/levencode-labs/deploom-npm"
PINS = {
    "win32-x64": (15326304710, "3330b8fb4f7bb24b4f2dc9ee30a3deab94fd0edf51b41416e56588ee1537debb"),
    "linux-x64": (15326980281, "55e793bdcbf3c538ef6408e7aa55ddf4e43bc2de73a1c122d71f236e57c69689"),
    "linux-arm64": (15326995144, "4290a40e5ed598113ca836609010fa624e47230cfb00ffe987b7a1ff68914158"),
    "darwin-arm64": (15326039737, "9923916b23c90ee3c310032c9b87c9b15b870e6f9deb75ddd70585bf2bcd5370"),
}


def request(path):
    url = API + path
    req = Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "DepLoom-selector-qualification"})
    req.add_unredirected_header("Authorization", "Bearer " + os.environ["GH_TOKEN"])
    return req


def api(path):
    try:
        with urlopen(request(path), timeout=30) as response:
            if response.geturl() != API + path:
                raise ValueError("qualified metadata redirected")
            return json.loads(response.read(1_048_576))
    except OSError:
        raise RuntimeError("could not read pinned qualification metadata") from None


def receive(root, target, pin):
    artifact_id, expected = pin
    path = f"/actions/artifacts/{artifact_id}"
    info = api(path)
    run = info["workflow_run"]
    if (info["name"], info["digest"], info["expired"], run["id"], run["head_sha"]) != (
        "cli-postmerge-" + target, "sha256:" + expected, False, RUN, HEAD
    ):
        raise ValueError("unexpected platform qualification artifact")
    archive = root / (target + ".zip")
    digest = hashlib.sha256()
    total = 0
    try:
        with urlopen(request(path + "/zip"), timeout=40) as response, archive.open("xb") as out:
            if not response.geturl().startswith("https://"):
                raise ValueError("non-HTTPS ZIP response")
            while chunk := response.read(256 * 1024):
                total += len(chunk)
                if total > 256 * 1024 * 1024:
                    raise ValueError("qualification archive exceeds limit")
                digest.update(chunk)
                out.write(chunk)
    except OSError:
        raise RuntimeError("could not download pinned platform archive") from None
    if digest.hexdigest() != expected:
        raise ValueError("qualification ZIP digest changed")
    tgz = root / ("deploom-" + target + "-0.2.32.tgz")
    with ZipFile(archive) as source, tgz.open("xb") as out:
        pkg, = (row for row in source.infolist() if row.filename.endswith(".tgz"))
        receipt, = (row for row in source.infolist() if row.filename.endswith("archive.sha256"))
        if pkg.file_size > 256 * 1024 * 1024 or receipt.file_size > 512:
            raise ValueError("qualification ZIP member exceeds limit")
        want = source.read(receipt).decode("utf-8-sig").split()[0]
        if not re.fullmatch(r"[a-f0-9]{64}", want):
            raise ValueError("missing offline archive receipt")
        with source.open(pkg) as member:
            h = hashlib.sha256()
            while chunk := member.read(256 * 1024):
                h.update(chunk)
                out.write(chunk)
        if h.hexdigest() != want:
            raise ValueError("native TGZ digest changed")
    archive.unlink()
    return target, {"path": str(tgz), "sha256": want}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run = api(f"/actions/runs/{RUN}")
    if (run["head_sha"], run["conclusion"], run["path"]) != (
        HEAD, "success", ".github/workflows/postmerge-cli-qualification.yml"
    ):
        raise ValueError("qualification run is not the pinned successful run")
    root = args.output.resolve()
    root.mkdir()
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = dict(pool.map(lambda arg: receive(root, *arg), PINS.items()))
    (root / "inputs.json").write_text(json.dumps(rows), encoding="utf-8")
