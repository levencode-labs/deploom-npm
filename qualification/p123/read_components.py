"""Read public GitHub releases into memory. No credentials, install, import or extraction."""
from __future__ import annotations

import argparse
import base64
import csv
import datetime as dt
import gzip
import hashlib
import http.client
import io
import json
import re
import stat
import tarfile
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from email.parser import BytesParser
from pathlib import Path


# Static source anchors, never candidate or inferred publication hashes.
# See COMPONENT_READBACK.md for the source inventory recipe.
TARGETS = {
    "wave2": {
        "core": ("0.1.23", "d9f6e149994c9587fe4c375d9e801008bf93e69d",
                 "fa6058652eef35940d6152b63749d902548661da9ae93888dfd8671ed8ff1860"),
        "mcp": ("0.2.36", "435cd5be866336cc832aaa37163ba20cf8e58fff",
                "b2801564794a873c117dab9d6c9b59671628a2e0447f38298e3182c6fc37176a"),
    },
    "wave1": {
        "core": ("0.1.23", "d9f6e149994c9587fe4c375d9e801008bf93e69d",
                 "fa6058652eef35940d6152b63749d902548661da9ae93888dfd8671ed8ff1860"),
        "mcp": ("0.2.35", "3cca15d1aa968464182fdd6efa172796eb92e873",
                "aaf5c8b544026c8e7fc426dfc792b11bacb26156b6f305048a49481de1b00528"),
    },
    "historical": {
        "core": ("0.1.22", "8c65fc7311062169d1b1e058c5463a39efaed3d9",
                 "0b6b5a71a0973765acd8d4819467da8877bdd0f02ac89f1e9238411820541ac9"),
        "mcp": ("0.2.34", "0c990137e3b713f944cd7a053f04d0e8470af337",
                "b67fcc3b04275fc5d8da7015b7b0e23825bf4fcfba2cb12529b4b63ed78c2ca3"),
    },
}
MCP = {
    "wave2": ("d9f6e149994c9587fe4c375d9e801008bf93e69d",
              "60c1eeafe442d93a90e9b8e698ae954e17fe135c997e3baa222aa6132dee7a08"),
    "wave1": ("c82cc9ff459960f8e814516ef90a262243df32d6",
              "2c171d5fdc1638c1be6235cfb0b860492029ea22ed9cf449f02cd1464a230d4c"),
    "historical": ("8c65fc7311062169d1b1e058c5463a39efaed3d9",
                   "02ee330bb089f5c1947960f99ad3b1fe65cce527eb27ba48df0d989f1030442f"),
}
STAGE_A = "508782b308f8ad3e2597a6e0b7e830476bb64c55cfa8c2f2fc6c1a5d8d245819"
TYPESCRIPT = "56e689701bb867f2952cba4720db1248efc0084d85aebcad5612c9e37abe840d"
EVIDENCE = "RELEASE-EVIDENCE.json"
SUMS = "SHA256SUMS.txt"
MIB = 1024 * 1024


class Mismatch(Exception):
    pass


class Blocked(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Mismatch(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def hashes(items):
    return {name: sha(raw) for name, raw in items.items()}


def inventory(items):
    return sha(json.dumps(hashes(items), sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())


def parse(raw):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "DUPLICATE_JSON_FIELD")
        return obj

    return json.loads(raw, object_pairs_hook=unique)


class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urlsplit(newurl)
        require(urllib.parse.urlsplit(req.full_url).netloc == "github.com" and target.scheme == "https"
                and target.netloc == "release-assets.githubusercontent.com"
                and not target.fragment, "UNEXPECTED_REDIRECT")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def get(url, limit, stage):
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "DepLoom-release-readback"})
        with urllib.request.build_opener(ReleaseRedirect()).open(request, timeout=40) as response:
            require(response.status == 200, "UNEXPECTED_RESPONSE")
            raw = response.read(limit + 1)
            require(0 < len(raw) <= limit, "RESPONSE_SIZE")
            return raw
    except urllib.error.HTTPError as exc:
        raise Blocked(f"{stage}_HTTP_{exc.code}") from None
    except (OSError, http.client.HTTPException):
        raise Blocked(f"{stage}_UNAVAILABLE") from None


def api(repo, path, stage):
    return parse(get(f"https://api.github.com/repos/{repo}/{path}", 2 * MIB, stage))


def verify_run(identity, workflow, url):
    repo = identity["repository"]
    prefix = f"https://github.com/{repo}/actions/runs/"
    require(re.fullmatch(re.escape(prefix) + r"[1-9][0-9]{0,18}", url), "WORKFLOW_URL")
    run_id = url.removeprefix(prefix)
    run = api(repo, "actions/runs/" + run_id, "WORKFLOW")
    release = workflow == "release.yml"
    require(run["html_url"] == url and run["id"] == int(run_id)
            and run["repository"]["full_name"] == repo
            and run["path"] == ".github/workflows/" + workflow
            and run["event"] in ({"push", "workflow_dispatch"} if release else {"push"})
            and run["head_sha"] == identity["commit"]
            and run["head_branch"] == (identity["tag"] if release else "main"), "WORKFLOW_SOURCE")
    if run["status"] != "completed":
        raise Blocked("WORKFLOW_NOT_FINISHED")
    require(run["conclusion"] == "success", "WORKFLOW_NOT_GREEN")


def read_assets(release, identity, wheel, sdist):
    repo, tag = identity["repository"], identity["tag"]
    names = {wheel, sdist, EVIDENCE, SUMS}
    assets = {item["name"]: item for item in release["assets"]}
    require(set(assets) == names and len(release["assets"]) == 4, "ASSET_SET")

    def download(name):
        item = assets[name]
        url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
        limit = 32 * MIB if name in {wheel, sdist} else 65536
        require(item["state"] == "uploaded" and item["browser_download_url"] == url
                and type(item["size"]) is int and 0 < item["size"] <= limit, "ASSET_METADATA")
        raw = get(url, item["size"], "ASSET")
        require(len(raw) == item["size"] and "sha256:" + sha(raw) == item["digest"], "ASSET_DIGEST")
        return name, raw

    with ThreadPoolExecutor(4) as pool:
        data = dict(pool.map(download, sorted(names)))
    rows = data[SUMS].decode("ascii").splitlines()
    require(sorted(rows) == sorted(sha(data[name]) + "  " + name for name in names - {SUMS}), "CHECKSUMS")
    evidence = parse(data[EVIDENCE])
    require(all(evidence[key] == val for key, val in identity.items())
            and evidence["status"] == "EXACT_SOURCE_DISTRIBUTION_CHECKS_PASS", "EVIDENCE_IDENTITY")
    require(evidence["artifacts"] == [
        {"name": name, "bytes": len(data[name]), "sha256": sha(data[name])}
        for name in (wheel, sdist)], "EVIDENCE_DISTRIBUTIONS")
    receipt = {n: {"url": assets[n]["browser_download_url"], "digest": "sha256:" + sha(b), "size": len(b)}
               for n, b in data.items()}
    return data, evidence, receipt


def read_archive(raw, root=""):
    files, seen, total = {}, set(), 0

    def accept(name, directory, size):
        nonlocal total
        name = name.removesuffix("/") if directory else name
        require(name not in seen and len(seen) < 3000 and len(name) <= 512
                and "\\" not in name and ":" not in name and "\0" not in name
                and all(p not in {"", ".", ".."} for p in name.split("/")), "UNSAFE_MEMBER")
        seen.add(name)
        total += size
        require(0 <= size <= 16 * MIB and total <= 64 * MIB, "EXPANDED_SIZE")
        if root:
            require((directory and name == root) or name.startswith(root + "/"), "SDIST_ROOT")
        return name.removeprefix(root + "/")

    if root:
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            payload = stream.read(64 * MIB + 1)
        require(len(payload) <= 64 * MIB, "TAR_SIZE")
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as archive:
            for item in archive:
                require(item.isdir() or (item.isfile() and not item.issparse()), "UNSAFE_TAR_MEMBER")
                name = accept(item.name, item.isdir(), item.size)
                if item.isfile():
                    files[name] = archive.extractfile(item).read()
    else:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for item in archive.infolist():
                require(item.filename == item.orig_filename and stat.S_IFMT(item.external_attr >> 16)
                        in {0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG}, "UNSAFE_ZIP_MEMBER")
                name = accept(item.filename, item.is_dir(), item.file_size)
                if not item.is_dir():
                    files[name] = archive.read(item)
    return files


def check_record(wheel, prefix):
    record = prefix + "RECORD"
    rows = list(csv.reader(io.StringIO(wheel[record].decode("utf-8"))))
    expected = []
    for name, data in wheel.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
        expected.append([name, "", ""] if name == record else [name, "sha256=" + digest, str(len(data))])
    require(sorted(rows) == sorted(expected), "WHEEL_RECORD")


def subset(files, prefix):
    return {n.removeprefix(prefix): raw for n, raw in files.items() if n.startswith(prefix)}


def mcp_payload(source, evidence, channel):
    pin, manifest_hash = MCP[channel]
    raw = source["release-manifest.json"]
    require(sha(raw) == manifest_hash, "MCP_MANIFEST_PIN")
    manifest = parse(raw)
    core = manifest["core"]
    embedded = subset(source, "upstream/deploom/")
    require(manifest["mcpVersion"] == evidence["version"]
            and core["repository"] == "https://github.com/levencode-labs/deploom-core"
            and core["revision"] == pin == evidence["corePin"]
            and core["version"] == TARGETS[channel]["core"][0]
            and hashes(embedded) == core["files"] and inventory(embedded) == core["contentSha256"],
            "EMBEDDED_CORE")
    skill = subset(source, "skills/deploom-upgrade/")
    contract_raw = skill.pop("contract.json")
    contract = parse(contract_raw)
    require(sha(contract_raw) == manifest["skillManifestSha256"] and "SKILL.md" in skill
            and contract["name"] == "deploom-upgrade" and hashes(skill) == contract["files"]
            and inventory(skill) == contract["bundleSha256"] == manifest["skill"]["bundleSha256"]
            and contract["contractVersion"] == manifest["skill"]["contractVersion"], "BUNDLED_SKILL")
    ts = subset(source, "vendor/typescript/")
    require(inventory(ts) == TYPESCRIPT, "PARSER_BUNDLE")
    resources = {"release-manifest.json": raw}
    for key, name in (("schemaSha256", "upgrade-blueprint.schema.json"),
                      ("workspaceSchemaSha256", "workspace-upgrade-blueprint.schema.json")):
        resources[name] = source["contracts/" + name]
        require(sha(resources[name]) == manifest[key], "BLUEPRINT_SCHEMA")
    for name in ("scripts/install_skill.py", "scripts/check_skill.py", "scripts/skill_integrity.py"):
        resources[name] = source[name]
    resources.update({n: b for n, b in source.items() if n.startswith("skills/deploom-upgrade/")})
    resources.update({"typescript/" + n: b for n, b in ts.items()})
    expected = {n[4:]: b for n, b in source.items() if n.startswith("src/deploom_mcp/")}
    expected.update({"deploom_mcp/resources/" + n: b for n, b in resources.items()})
    expected.update({"deploom_mcp/_core/" + n: b for n, b in embedded.items()})
    return expected, {
        "manifestSha256": manifest_hash, "coreRevision": pin, "coreVersion": core["version"],
        "coreFiles": len(embedded), "coreSha256": inventory(embedded),
        "legacyVersionFile": embedded["VERSION"].decode().strip(),
        "skillContract": contract["contractVersion"], "skillContractSha256": sha(contract_raw),
        "skillFiles": len(skill), "skillBundleSha256": inventory(skill),
    }


def verify_distributions(data, evidence, channel, component, stem, pin):
    wheel = read_archive(data[stem + "-py3-none-any.whl"])
    source = read_archive(data[stem + ".tar.gz"], stem)
    info = stem + ".dist-info/"
    check_record(wheel, info)
    project = tomllib.loads(source["pyproject.toml"].decode())["project"]
    # These pinned projects contain simple constraints with no markers/extras.
    def requirements(values):
        def sort_constraints(value):
            name, constraints = re.fullmatch(r"([A-Za-z0-9_-]+)(.*)", value).groups()
            return name, sorted(constraints.split(","))
        return sorted(map(sort_constraints, values))

    for raw in (source["PKG-INFO"], wheel[info + "METADATA"]):
        metadata = BytesParser().parsebytes(raw, headersonly=True)
        require(metadata.get_all("Name") == [evidence["package"]] == [project["name"]]
                and metadata.get_all("Version") == [evidence["version"]] == [project["version"]], "PACKAGE_ID")
        require(requirements(metadata.get_all("Requires-Dist", [])) == requirements(project["dependencies"]),
                "RUNTIME_DEPENDENCIES")
    scripts = ["[console_scripts]"] + [f"{k} = {v}" for k, v in sorted(project["scripts"].items())]
    require(wheel[info + "entry_points.txt"].decode().strip().splitlines() == scripts, "ENTRY_POINTS")
    require(set(subset(wheel, info)) == {"licenses/LICENSE", "METADATA", "RECORD", "WHEEL",
                                         "entry_points.txt", "top_level.txt"}, "WHEEL_METADATA_SET")
    mcp = component == "mcp"
    generated = ("src/" if mcp else "") + "deploom_" + component + ".egg-info/"
    require(set(subset(source, generated)) == {"PKG-INFO", "SOURCES.txt", "dependency_links.txt",
                                               "entry_points.txt", "requires.txt", "top_level.txt"},
            "SDIST_METADATA_SET")
    require(source["setup.cfg"].decode().splitlines() == ["[egg_info]", "tag_build = ", "tag_date = 0", ""],
            "GENERATED_BUILD_CONFIG")
    exclude = (generated, "upstream/deploom/", "vendor/typescript/") if mcp else (generated,)
    eol = {"README.md", "LICENSE", "MANIFEST.in" if mcp else "pyproject.toml"}
    if mcp:
        eol.update("src/deploom_mcp/" + f for f in ("migration_usage.cjs", "standalone_audit_guard.cjs",
                                                   "records-public.hex", "records-seed.json"))
    original = {n: b.replace(b"\r\n", b"\n") if n in eol else b for n, b in source.items()
                if not n.startswith(exclude) and n not in {"PKG-INFO", "setup.cfg"}}
    require(inventory(original) == pin, "SDIST_SOURCE_PIN")
    if mcp:
        expected, details = mcp_payload(source, evidence, channel)
    else:
        # VERSION is the legacy generator stamp, already source-pinned. The
        # distribution version is in pyproject.toml, PKG-INFO and METADATA.
        details = {"legacyVersionFile": source["VERSION"].decode().strip()}
        expected = {n: b for n, b in source.items() if n.startswith("document_locales/")
                    or ("/" not in n and n.endswith(".py") and n != "setup.py")}
        for n in ("VERSION", "settings.schema.json", "dependency-knowledge.schema.json",
                  "document_locales/en.json", "document_locales/ru.json"):
            expected[stem + ".data/data/share/deploom-core/" + n] = source[n]
    require({n: b for n, b in wheel.items() if not n.startswith(info)} == expected, "WHEEL_PAYLOAD")
    return {"sourceFiles": len(original), "sourceInventorySha256": pin, "wheelFiles": len(wheel),
            "wheelPayloadSha256": inventory(expected), **details}


def historical_identity(identity, receipt):
    path = Path(__file__).resolve().parents[2] / "ci/release-a/published-components.json"
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    require(sha(raw) == STAGE_A, "STAGE_A_PIN")
    anchor, = [row for row in parse(raw)["components"] if row["package"] == identity["package"]]
    require(all(anchor[key] == value for key, value in identity.items())
            and anchor["assets"] == receipt["assets"] and anchor["releaseId"] == receipt["releaseId"]
            and anchor["publishedAt"] == receipt["publishedAt"]
            and receipt["run"] == f"https://github.com/{identity['repository']}/actions/runs/{anchor['run']}",
            "HISTORICAL_RECEIPT")


def verify(component, channel, identity):
    repo, tag = identity["repository"], identity["tag"]
    release = api(repo, "releases/tags/" + tag, "RELEASE")
    require(release["tag_name"] == tag and release["draft"] is False and release["prerelease"] is False
            and release["target_commitish"] == identity["commit"]
            and release["html_url"] == f"https://github.com/{repo}/releases/tag/{tag}"
            and type(release["id"]) is int and release["id"] > 0
            and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", release["published_at"]),
            "RELEASE_IDENTITY")
    ref = api(repo, "git/ref/tags/" + tag, "TAG_REF")
    tag_sha = ref["object"]["sha"]
    require(ref["ref"] == "refs/tags/" + tag and ref["object"]["type"] == "tag"
            and re.fullmatch("[a-f0-9]{40}", tag_sha), "ANNOTATED_TAG_REQUIRED")
    annotated = api(repo, "git/tags/" + tag_sha, "TAG_OBJECT")
    require(annotated["sha"] == tag_sha and annotated["tag"] == tag
            and annotated["object"]["type"] == "commit"
            and annotated["object"]["sha"] == identity["commit"], "TAG_TARGET")
    identity = {**identity, "tagObject": tag_sha}
    stem = identity["package"].replace("-", "_") + "-" + identity["version"]
    data, evidence, assets = read_assets(release, identity, stem + "-py3-none-any.whl", stem + ".tar.gz")
    workflows = {"ci.yml", "audit.yml"} if component == "mcp" else {"ci.yml"}
    require(set(evidence["mainCiRuns"]) == workflows, "REQUIRED_MAIN_RUNS")
    checks = {"release.yml": evidence["run"], **evidence["mainCiRuns"]}
    with ThreadPoolExecutor(len(checks)) as pool:
        list(pool.map(lambda name: verify_run(identity, name, checks[name]), checks))
    details = verify_distributions(data, evidence, channel, component, stem, TARGETS[channel][component][2])
    immutable = release.get("immutable")
    receipt = {**identity, "releaseId": release["id"], "publishedAt": release["published_at"],
               "release": release["html_url"], "hostImmutable": immutable if type(immutable) is bool else None,
               "assets": assets, "run": evidence["run"], "mainCiRuns": evidence["mainCiRuns"], **details}
    if channel == "historical":
        historical_identity(identity, receipt)
    return {**receipt, "status": "PASS"}


def check(component, channel):
    version, commit, _ = TARGETS[channel][component]
    identity = {"repository": "levencode-labs/deploom-" + component, "package": "deploom-" + component,
                "version": version, "tag": "v" + version, "commit": commit}
    try:
        return verify(component, channel, identity)
    except Blocked as exc:
        return {**identity, "status": "BLOCKED", "reason": str(exc)}
    except Mismatch as exc:
        return {**identity, "status": "FAIL", "reason": str(exc)}
    except Exception:
        # Do not expose untrusted archive paths, signed redirects or network details.
        return {**identity, "status": "FAIL", "reason": "UNREADABLE_OR_MALFORMED_INPUT"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=TARGETS, default="wave1")
    parser.add_argument("--component", choices=("core", "mcp", "both"), default="both")
    args = parser.parse_args()
    names = ["core", "mcp"] if args.component == "both" else [args.component]
    with ThreadPoolExecutor(len(names)) as pool:
        rows = list(pool.map(lambda name: check(name, args.channel), names))
    states = {row["status"] for row in rows}
    result = "FAIL" if "FAIL" in states else "BLOCKED" if "BLOCKED" in states else "PASS"
    print(json.dumps({"schema": 1, "scope": "PUBLIC_COMPONENT_READBACK_ONLY", "channel": args.channel,
                      "observedAt": dt.datetime.now(dt.UTC).isoformat(), "status": result,
                      "components": rows}, sort_keys=True, indent=2))
    return {"PASS": 0, "FAIL": 1, "BLOCKED": 2}[result]


if __name__ == "__main__":
    raise SystemExit(main())
