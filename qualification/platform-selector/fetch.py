"""Read the four accepted offline archives from a fixed successful qualification run."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "postmerge-cli"))
from stage import MCP_HEAD, MCP_VERSION, CORE_HEAD, WHEEL_SHA

RUN = 46329701587
ATTEMPT = 1
HEAD = "380c7f9a0f7c28c106e3aa2dab5cd9e8ba533394"
API = "https://api.github.com/repos/levencode-labs/deploom-npm"
PINS = {
    "win32-x64": (15337996388, "783e0996c8ce166eb70e685e91ab910307df3d3fbf06a8ec4f3c742f6a3ea359"),
    "linux-x64": (15337278141, "155bee405bfb2ff894ffc44720d71e4a104cf258b5823582704478348967c5e5"),
    "darwin-arm64": (15337278125, "6623d4f8c58d266d075915b487c3296257acc365c9513e8e10756c5af95e09fa"),
    "linux-arm64": (15337202368, "e8760172fc3e9ca4308df320d4fa20de4fb1161b45ad350a5e20bab6d2cf4999"),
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
        staged, = (row for row in source.infolist() if row.filename.endswith("stage-identity.json"))
        if staged.is_dir() or staged.file_size > 4096:
            raise ValueError("unexpected historical staging identity")
        identity = json.loads(source.read(staged))
        if tuple(identity.get(field) for field in ("mcpVersion", "mcpHead", "coreHead", "wheelSha256")) != (
            MCP_VERSION, MCP_HEAD, CORE_HEAD, WHEEL_SHA
        ):
            raise ValueError("qualified native archive differs from the accepted MCP/Core baseline")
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
    if (run["id"], run["head_sha"], run["status"], run["conclusion"], run["run_attempt"], run["path"]) != (
        RUN, HEAD, "completed", "success", ATTEMPT, ".github/workflows/postmerge-cli-qualification.yml"
    ):
        raise ValueError("qualification run is not the pinned successful run")
    root = args.output.resolve()
    root.mkdir()
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = dict(pool.map(lambda arg: receive(root, *arg), PINS.items()))
    (root / "inputs.json").write_text(json.dumps(rows), encoding="utf-8")
