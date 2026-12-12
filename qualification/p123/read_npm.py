"""Read back a public npm release for either wave or replay the retained Stage A.

Requires Python 3.11+ and gh with attestation trusted-root and verify. Uses
anonymous HTTPS reads only, never installs or executes the downloaded packages.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile

from read_components import Blocked, Mismatch, MIB, MCP, api, check, get, parse, require, sha

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "ci"), str(ROOT / "qualification/postmerge-cli")]
import stage
from installed_release_guard import validate_lock
from published_release_checks import REPO, archive_entries, verify_bundle, verify_integrity
from verify_archive_payloads import verify as verify_payloads

VERSIONS = {"0.2.31": ("historical", "0.2.34"), "0.2.32": ("wave1", "0.2.35"),
            "0.2.33": ("wave2", "0.2.36")}
PREVIOUS = "a000d33d72aa47fd734cc627a30bbf5c76d7a37d"
REPO_URL = "https://github.com/" + REPO
WORKFLOW = ".github/workflows/publish-npm.yml"
SLSA = "https://slsa.dev/provenance/v1"
PLATFORMS = {"win32-x64", "linux-x64", "linux-arm64", "darwin-arm64"}
PACKAGE = "@levencode/deploom"


def source(report, ref):
    tag, commit = report["tag"], report["commit"]
    oid = ref["object"]["sha"]
    require(ref["ref"] == "refs/tags/" + tag and ref["object"]["type"] == "tag"
            and re.fullmatch("[a-f0-9]{40}", oid), "ANNOTATED_TAG_REQUIRED")
    obj = api(REPO, "git/tags/" + oid, "TAG_OBJECT")
    require(obj["sha"] == oid and obj["tag"] == tag and obj["object"]["type"] == "commit"
            and obj["object"]["sha"] == commit, "TAG_TARGET")
    if report["version"] == "0.2.31":
        require(commit == PREVIOUS and oid == "4b5c0a3c60d8b2766b8428cacc36925f01bc2899", "STAGE_A_TAG")
    main = api(REPO, "git/ref/heads/main", "MAIN")
    head = main["object"]["sha"]
    require(main["ref"] == "refs/heads/main" and main["object"]["type"] == "commit"
            and re.fullmatch("[a-f0-9]{40}", head), "MAIN_REF")
    if commit != head:
        comparison = api(REPO, f"compare/{commit}...{head}?per_page=1", "COMPARE_MAIN")
        require(comparison["status"] == "ahead" and comparison["behind_by"] == 0
                and comparison["base_commit"]["sha"] == comparison["merge_base_commit"]["sha"] == commit,
                "RELEASE_NOT_ON_MAIN")
    report.update(tagObject=oid, mainCommit=head, releaseOnMain=True)
    raw = get(f"https://raw.githubusercontent.com/{REPO}/{commit}/ci/mcp-release.json", 16384, "LOCK")
    lock = validate_lock(parse(raw))
    require(lock["version"] == VERSIONS[report["version"]][1], "MCP_CHANNEL")
    return lock


def registry(report, record, catalog):
    version = report["version"]
    dist = record["dist"]
    require(record["name"] == catalog["name"] == PACKAGE and record["version"] == version
            and catalog["versions"][version]["dist"]["integrity"] == dist["integrity"]
            and re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", dist["integrity"])
            and dist["tarball"] == f"https://registry.npmjs.org/{PACKAGE}/-/deploom-{version}.tgz",
            "REGISTRY_IDENTITY")
    url = f"https://registry.npmjs.org/-/npm/v1/attestations/@levencode%2fdeploom@{version}"
    require(dist["attestations"]["url"] == url
            and dist["attestations"]["provenance"]["predicateType"] == SLSA, "REGISTRY_PROVENANCE_URL")
    if VERSIONS[version][0] != "historical":
        require(catalog["dist-tags"]["latest"] == version, "LATEST_TAG")
    report.update(integrity=dist["integrity"], registryTarball=dist["tarball"])
    return parse(get(url, 2 * MIB, "NPM_ATTESTATIONS"))


def release_assets(report, release):
    tag = report["tag"]
    require(release["tag_name"] == tag and release["target_commitish"] in ("main", report["commit"])
            and release["immutable"] is True and release["draft"] is False and release["prerelease"] is False
            and release["html_url"] == f"{REPO_URL}/releases/tag/{tag}", "IMMUTABLE_RELEASE_REQUIRED")
    report.update(hostImmutable=True, release=release["html_url"], releaseId=release["id"],
                  publishedAt=release["published_at"])
    assets = {item["name"]: item for item in release["assets"]}
    require(len(assets) == len(release["assets"]) == 5 and "upstream.json" in assets, "ASSET_SET")
    for name, item in assets.items():
        limit = 65536 if name == "upstream.json" else 256 * MIB
        require(item["browser_download_url"] == f"{REPO_URL}/releases/download/{tag}/{name}"
                and item["state"] == "uploaded" and 0 < item["size"] <= limit
                and re.fullmatch("sha256:[0-9a-f]{64}", item["digest"]), "ASSET_METADATA")
    return assets


def github_asset(directory, name, asset):
    raw = get(asset["browser_download_url"], asset["size"], "RELEASE_ASSET")
    require(len(raw) == asset["size"] and "sha256:" + sha(raw) == asset["digest"], "ASSET_DIGEST")
    (directory / name).write_bytes(raw)


def provenance(rows, report, subjects):
    matches = []
    for row in rows["attestations"]:
        bundle = row["bundle"]
        body = parse(base64.b64decode(bundle["dsseEnvelope"]["payload"], validate=True))
        if body["predicateType"] == SLSA:
            matches.append((bundle, body))
    require(len(matches) == 1, "UNIQUE_SLSA_BUNDLE")
    bundle, statement = matches[0]
    require(statement["_type"] == "https://in-toto.io/Statement/v1" and len(statement["subject"]) == len(subjects)
            and {row["name"]: row["digest"] for row in statement["subject"]} == subjects, "SIGNED_SUBJECTS")
    ref = "refs/tags/" + report["tag"]
    definition = statement["predicate"]["buildDefinition"]
    workflow = definition["externalParameters"]["workflow"]
    require(workflow == {"repository": REPO_URL, "path": WORKFLOW, "ref": ref}
            and definition["resolvedDependencies"] == [
                {"uri": f"git+{REPO_URL}@{ref}", "digest": {"gitCommit": report["commit"]}}
            ], "SIGNED_SOURCE")
    invocation = statement["predicate"]["runDetails"]["metadata"]["invocationId"]
    match = re.fullmatch(re.escape(REPO_URL) + r"/actions/runs/([1-9][0-9]{0,18})/attempts/[1-9][0-9]*", invocation)
    require(match, "SIGNED_RUN_URL")
    return bundle, int(match[1])


def verify_provenance(directory, report, assets, npm):
    digest = assets["upstream.json"]["digest"]
    rows = api(REPO, "attestations/" + digest, "GITHUB_ATTESTATIONS")
    subjects = {name: {"sha256": asset["digest"][7:]} for name, asset in assets.items()}
    github_bundle, run = provenance(rows, report, subjects)
    npm_subject = f'pkg:npm/%40levencode/deploom@{report["version"]}'
    npm_bundle, npm_run = provenance(npm, report, {
        npm_subject: {"sha512": base64.b64decode(report["integrity"][7:], validate=True).hex()}})
    require(run == npm_run, "PUBLISH_RUN_MISMATCH")
    if report["version"] == "0.2.31":
        require(run == 46189422301, "STAGE_A_RUN")
    workflow = api(REPO, f"actions/runs/{run}", "PUBLISH_WORKFLOW")
    require(workflow["repository"]["full_name"] == REPO and workflow["id"] == run
            and workflow["head_branch"] == report["tag"] and workflow["head_sha"] == report["commit"]
            and workflow["path"] == WORKFLOW and workflow["event"] == "push", "PUBLISH_SOURCE")
    report.update(run=f"{REPO_URL}/actions/runs/{run}")
    if workflow["status"] != "completed":
        raise Blocked("PUBLISH_NOT_FINISHED")
    require(workflow["conclusion"] == "success", "PUBLISH_FAILED")

    def gh(*args):
        try:
            return subprocess.check_output(["gh", *args], cwd=directory, stderr=subprocess.DEVNULL,
                                           timeout=120, env=environment)
        except (OSError, subprocess.TimeoutExpired):
            raise Blocked("GH_ATTESTATION_UNAVAILABLE") from None
        except subprocess.CalledProcessError:
            if args[1] == "trusted-root":
                raise Blocked("GH_TRUSTED_ROOT_UNAVAILABLE") from None
            raise Mismatch("SIGNATURE_VERIFICATION_FAILED") from None

    environment = {key: value for key, value in os.environ.items() if key not in {"GH_TOKEN", "GITHUB_TOKEN"}}
    environment.update(GH_CONFIG_DIR=str(directory / "gh"), GH_NO_UPDATE_NOTIFIER="1", GH_HOST="github.com")
    trust = directory / "trusted-root.jsonl"
    trust.write_bytes(gh("attestation", "trusted-root"))
    for artifact, algorithm, bundle in [("github.json", "sha256", github_bundle), ("npm.json", "sha512", npm_bundle)]:
        path = directory / artifact
        path.write_text(json.dumps(bundle), encoding="utf-8")
        files = list(assets) if algorithm == "sha256" else ["registry.tgz"]
        for name in files:
            verify_bundle(gh, directory / name, algorithm, path, trust, report["tag"], commit=report["commit"])
    report.update(provenanceVerified=True, trustedRootSha256=stage.charge(trust))


def verify_second_wave(lock, wheel):
    # The npm lock has already passed the published allowlist. Independently
    # re-read MCP's tag, CI, wheel RECORD and sdist from the published release.
    item = check("mcp", "wave2")
    if item["status"] == "BLOCKED":
        raise Blocked("MCP_WAVE2_UNAVAILABLE")
    require(item["status"] == "PASS" and item["hostImmutable"] is True
            and item["commit"] == lock["commit"] and item["version"] == lock["version"]
            and item["coreRevision"] == lock["coreRevision"]
            and item["assets"][wheel.name]["digest"] == "sha256:" + stage.charge(wheel),
            "MCP_WAVE2_IDENTITY")
    return item["run"]


def archives(directory, report, release, lock, npm):
    assets = release_assets(report, release)
    github_asset(directory, "upstream.json", assets["upstream.json"])
    upstream = parse((directory / "upstream.json").read_bytes())
    entries = archive_entries(upstream, report["version"], assets)
    require(len(entries) == 4 and {r["platform"] for _, r in entries} == PLATFORMS, "FOUR_PLATFORMS")
    require(upstream["commit"] == report["commit"] and upstream["mcp"] == lock
            and upstream["integrity"] == report["integrity"] and upstream["coreRevision"] == lock["coreRevision"],
            "UPSTREAM_LOCK")
    report.update(upstreamSha256=stage.charge(directory / "upstream.json"), mcp=lock)

    def download(row):
        name, entry = row
        github_asset(directory, name, assets[name])
        verify_integrity(directory / name, entry)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(download, entries))
    raw = get(report["registryTarball"], upstream["bytes"], "NPM_TARBALL")
    require(raw == (directory / upstream["tarball"]).read_bytes(), "REGISTRY_BYTES")
    (directory / "registry.tgz").write_bytes(raw)
    report.update(registrySha256=sha(raw))
    verify_provenance(directory, report, assets, npm)
    wheel = directory / lock["url"].split("/")[-1]
    wheel.write_bytes(get(lock["url"], 32 * MIB, "PUBLISHED_WHEEL"))
    require(stage.charge(wheel) == lock["sha256"], "WHEEL_DIGEST")
    channel = VERSIONS[report["version"]][0]
    if channel == "wave1":
        stage.verify_wheel(wheel, published=True)
    elif channel == "wave2":
        report["mcpReleaseRun"] = verify_second_wave(lock, wheel)
    with zipfile.ZipFile(wheel) as archive:
        raw = archive.read("deploom_mcp/resources/release-manifest.json")
        require(sha(raw) == MCP[channel][1], "EMBEDDED_MANIFEST")
        manifest = parse(raw)
    require(manifest["skill"] == upstream["skill"] and manifest["core"]["revision"] == lock["coreRevision"]
            and manifest["core"]["version"] == upstream["coreVersion"], "EMBEDDED_COMPONENTS")
    result = verify_payloads(directory, wheel, lock, report["version"])
    checked = result["archives"]
    for name, entry in entries:
        target = entry["platform"]
        with tarfile.open(directory / name) as archive:
            package = parse(archive.extractfile("package/package.json").read())
            require((package["name"], package["version"]) == (PACKAGE, report["version"]), "PACKAGE_IDENTITY")
            if target == "win32-x64":
                runtime = parse(archive.extractfile("package/runtime-manifest.json").read())
                require(runtime["mcpWheelSha256"] == lock["sha256"] and runtime["coreRevision"] == lock["coreRevision"]
                        and runtime["cliVersion"] == report["version"] and runtime["mcpVersion"] == lock["version"]
                        and runtime["skill"] == upstream["skill"], "WINDOWS_MANIFEST")
            else:
                receipt = parse(archive.extractfile("package/posix-offline.json").read())
                require(package["os"] == [target.split("-")[0]] and package["cpu"] == [target.split("-")[1]]
                        and receipt["version"] == report["version"] and receipt["target"] == target
                        and receipt["sha256"] == hashlib.file_digest(
                            archive.extractfile("package/portable-runtime.tar.gz"), "sha256").hexdigest(), "NATIVE_RECEIPT")
        checked[target].update(name=name, bytes=entry["bytes"], integrity=entry["integrity"])
    report.update(archives=checked, embeddedManifestSha256=sha(raw), coreVersion=upstream["coreVersion"],
                  skillBundleSha256=upstream["skill"]["bundleSha256"])


def read(report, directory):
    version, tag = report["version"], report["tag"]
    catalog = parse(get(stage.NPM_URL, 8 * MIB, "REGISTRY_CATALOG"))
    report.update(distTags=catalog["dist-tags"])
    observations = {}
    unavailable = []
    for key, load in [
        ("registry", lambda: parse(get(stage.NPM_URL + "/" + version, 2 * MIB, "REGISTRY"))),
        ("ref", lambda: api(REPO, "git/ref/tags/" + tag, "TAG_REF")),
        ("release", lambda: api(REPO, "releases/tags/" + tag, "RELEASE")),
    ]:
        try:
            observations[key] = load()
        except Blocked as exc:
            unavailable.append(str(exc))
    if unavailable:
        raise Blocked(",".join(unavailable))
    lock = source(report, observations["ref"])
    npm = registry(report, observations["registry"], catalog)
    archives(directory, report, observations["release"], lock, npm)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", choices=VERSIONS, default="0.2.32")
    parser.add_argument("--commit", required=True, help="Reviewed npm main SHA at tag creation")
    args = parser.parse_args()
    if not re.fullmatch("[a-f0-9]{40}", args.commit):
        parser.error("An exact lowercase commit SHA is required")
    report = dict(schema=1, scope="PUBLIC_NPM_READBACK_ONLY", repository=REPO, name=PACKAGE,
                  version=args.version, tag="npm-v" + args.version, commit=args.commit)
    try:
        with tempfile.TemporaryDirectory() as temp:
            read(report, Path(temp).resolve())
        report.update(status="PASS")
    except Blocked as exc:
        report.update(status="BLOCKED", reason=str(exc))
    except Mismatch as exc:
        report.update(status="FAIL", reason=str(exc))
    except Exception:
        # Never echo an untrusted archive member, registry field or signed redirect.
        report.update(status="FAIL", reason="UNREADABLE_OR_MALFORMED_INPUT")
    report.update(observedAt=dt.datetime.now(dt.UTC).isoformat())
    print(json.dumps(report, indent=2, sort_keys=True))
    return {"PASS": 0, "FAIL": 1, "BLOCKED": 2}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
