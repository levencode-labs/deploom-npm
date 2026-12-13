"""Rebuild the selected release contracts from exact public archives, without installing them."""
import argparse
import base64
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256, sha512
import io
import json
from pathlib import Path
import re
import time
from http.client import IncompleteRead
from urllib.error import HTTPError
import tarfile
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, build_opener

HERE = Path(__file__).resolve().parent
TRAINING = HERE.parents[1] / "knowledge/review/receiving-20261213/training.jsonl"
COHORT = "037131002e3dc6b6bf1ac1d308257675c7922a386b2b905dc2826cffe8dc15bb"
# Restrict this sample to one checkable relationship per direct package.
# Rank by working-case frequency, then stable target and source versions.
POLICY = {
    "@types/node": (21, "dependencies", "undici-types"),
    "@types/react": (7, "dependencies", "csstype"),
    "typescript": (6, "engines", "node"),
    "vue-tsc": (6, "dependencies", "@vue/language-core"),
    "eslint": (12, "dependencies", "espree"),
    "vite": (12, "dependencies", "rolldown"),
    "@babel/core": (14, "dependencies", "@babel/parser"),
    "vitest": (13, "peerDependencies", "@vitest/coverage-v8"),
    "@vitest/coverage-v8": (7, "peerDependencies", "vitest"),
    "@vitest/ui": (4, "peerDependencies", "vitest"),
    "@vitest/browser-playwright": (1, "peerDependencies", "vitest"),
    "react-dom": (11, "peerDependencies", "react"),
    "react-router-dom": (5, "dependencies", "react-router"),
    "postcss": (12, "dependencies", "source-map-js"),
    "sass": (6, "dependencies", "chokidar"),
    "workbox-window": (4, "dependencies", "workbox-core"),
    "storybook": (8, "dependencies", "@storybook/icons"),
    "@storybook/nextjs": (6, "peerDependencies", "storybook"),
    "@storybook/react-vite": (3, "dependencies", "@storybook/builder-vite"),
}
GROUPS = {"react":"react-routing", "routing":"react-routing", "build":"build-pwa", "pwa":"build-pwa"}


def require(value, reason):
    if not value:
        raise ValueError(reason)


def version(text):
    require(re.fullmatch(r"(?:0|[1-9][0-9]{0,7})(?:[.](?:0|[1-9][0-9]{0,7})){2}", text), "stable release")
    return tuple(map(int, text.split(".")))


def select():
    raw = TRAINING.read_bytes()
    require(sha256(raw).hexdigest() == COHORT, "changed working set")
    groups = defaultdict(list)
    for item in map(json.loads, raw.splitlines()):
        for name, area in item["directions"].items():
            if name not in POLICY:
                continue
            old, new = item["changes"][name]
            # Earlier Node typings often lack the undici-types dependency.
            if name == "@types/node" and min(version(old)[0], version(new)[0]) < 18:
                continue
            if name == "typescript" and new not in {"6.0.3", "7.0.2"}:
                continue
            groups[name,old,new].append((item["id"], GROUPS.get(area, area)))
    selected = []
    for name, (limit, prop, child) in POLICY.items():
        candidates = [k for k in groups if k[0] == name]
        def rank(key):
            return len(groups[key]), version(key[2]), version(key[1])
        for key in sorted(candidates, key=rank, reverse=True)[:limit]:
            _, old, new = key
            edges = groups[key]
            area, = {v for _,v in edges}
            dependency = child
            if name == "vite" and version(new)[0] < 8:
                dependency = "esbuild"
            if name == "eslint" and version(new)[0] == 8:
                dependency = "@eslint/js"
            selected.append({"package": name, "from": old, "to": new, "area": area,
                             "cases": sorted(k for k,_ in edges), "property": prop, "dependency": dependency})
    return selected


class RejectRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Unexpected npm redirect")


def read(url, limit):
    # Retry transient transfer failures only. Bad identities and digests are terminal.
    for attempt in range(3):
        try:
            with build_opener(RejectRedirect()).open(url, timeout=45) as response:
                require(response.status == 200, "npm response")
                raw = response.read(limit + 1)
                if response.headers.get("Content-Length") and len(raw) < int(response.headers["Content-Length"]):
                    raise IncompleteRead(raw)
            require(len(raw) <= limit, "resource too large")
            return raw
        except (OSError, IncompleteRead) as error:
            if attempt == 2 or (isinstance(error, HTTPError) and error.code not in {429, 500, 502, 503, 504}):
                raise
            time.sleep(2**attempt)


def fetch(name, release):
    """A tar stream is inspected in memory. No files are extracted to disk."""
    require(name in POLICY and version(release), "unselected release")
    endpoint = "https://registry.npmjs.org/" + quote(name, safe="@") + "/" + release
    metadata = json.loads(read(endpoint, 2_000_000))
    expected = "https://registry.npmjs.org/" + name + "/-/" + name.split("/")[-1] + "-" + release + ".tgz"
    require(metadata["dist"]["tarball"] == expected, "unexpected tarball origin")
    raw = read(expected, 16_000_000)
    require(metadata["dist"]["integrity"] == "sha512-" + base64.b64encode(sha512(raw).digest()).decode(),
            "tarball integrity mismatch")
    total = 0
    with tarfile.open(mode="r|gz", fileobj=io.BytesIO(raw)) as archive:
        for index, member in enumerate(archive):
            total += member.size
            require(total <= 128_000_000 and index < 8192, "archive limits")
            if member.isfile() and member.name.endswith("/package.json") and member.name.count("/") == 1:
                require(0 < member.size <= 256_000, "manifest limits")
                return metadata, archive.extractfile(member).read()
    raise ValueError("root package.json missing")


def field(manifest, prop, dep):
    value = manifest.get(prop, {}).get(dep)
    optional = prop == "peerDependencies" and manifest.get("peerDependenciesMeta", {}).get(dep, {}).get("optional", False)
    require(type(optional) is bool and (value is None or isinstance(value, str) and value.strip()), "invalid edge")
    return {"value": value, "optional": optional}


def build(load=fetch):
    rows = select()
    needed = defaultdict(set)
    for row in rows:
        for side in ("from", "to"):
            needed[row["package"],row[side]].add((row["property"],row["dependency"]))

    def extract(key):
        name, release = key
        metadata, raw = load(name, release)
        manifest = json.loads(raw)
        for document in (manifest, metadata):
            require((document["name"],document["version"]) == key, "release identity")
        fields = {}
        for prop, dependency in sorted(needed[key]):
            actual = field(manifest, prop, dependency)
            require(actual == field(metadata, prop, dependency), "release / registry disagreement")
            fields.setdefault(prop, {})[dependency] = actual
        return name + "@" + release, {"name": name, "version": release, "integrity": metadata["dist"]["integrity"],
                                      "manifestSha256": sha256(raw).hexdigest(), "fields": fields}

    with ThreadPoolExecutor(max_workers=6) as pool:
        releases = dict(pool.map(extract, sorted(needed)))
    for row in rows:
        for side, key in (("from", "before"), ("to", "target")):
            source = releases[row["package"]+"@"+row[side]]
            attr = source["fields"][row["property"]][row["dependency"]]
            row[key], row[key+"Optional"] = attr["value"], attr["optional"]
        require(row["target"], (row["package"],row["to"],"missing target declaration"))
    return {"schema":1, "trainingSha256":COHORT, "contracts":rows, "releases":releases}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True, help="read exact public npm JSON and tarballs")
    args = parser.parse_args()
    expected = json.loads((HERE / "contracts.json").read_bytes())
    require(build() == expected, "release contract drift")
    print("Replayed", len(expected["contracts"]), "edges from", len(expected["releases"]), "verified manifests")
