"""Common checks for the authenticated handoff and public npm readback."""
import base64
import hashlib

REPO = "levencode-labs/deploom-npm"
SIGNER = REPO + "/.github/workflows/publish-npm.yml"
RELEASE_SCHEMA = 2
RELEASE_PLATFORMS = {
    1: ("win32-x64", "linux-x64", "linux-arm64", "darwin-arm64"),
    RELEASE_SCHEMA: ("win32-x64", "linux-x64", "linux-arm64"),
}


def verify_bundle(gh, file, algorithm, bundle, trust, tag, *, commit=None):
    constraints = []
    if commit is not None:
        constraints = ["--source-digest", commit, "--signer-digest", commit, "--deny-self-hosted-runners"]
    gh("attestation", "verify", file.name, "--repo", REPO, "--digest-alg", algorithm,
       "--bundle", str(bundle), "--custom-trusted-root", str(trust),
       "--signer-workflow", SIGNER, "--source-ref", "refs/tags/" + tag, *constraints)


def archive_entries(data, version, assets):
    schema = data["schema"]
    if (type(schema) is not int or schema not in RELEASE_PLATFORMS
            or (data["repository"], data["name"], data["version"]) != (REPO, "@levencode/deploom", version)):
        raise ValueError("Upstream identity differs from release")
    primary = f"levencode-deploom-{version}.tgz"
    if data["tarball"] != primary:
        raise ValueError("Unexpected registry archive name")
    archives = [(primary, data)]
    native = data.get("platformArchives", [])
    targets = set(RELEASE_PLATFORMS[schema][1:])
    if schema == RELEASE_SCHEMA and (data.get("platform") != "win32-x64" or {entry["platform"] for entry in native} != targets):
        raise ValueError("Incomplete native archive list")
    for entry in native:
        target = entry["platform"]
        if target not in targets or entry["tarball"] != f"deploom-{target}-{version}.tgz":
            raise ValueError("Unexpected offline archive")
        archives.append((entry["tarball"], entry))
    if len(set(name for name, _ in archives)) != len(archives) or {name for name in assets if name.endswith(".tgz")} != {name for name, _ in archives}:
        raise ValueError("Archive list differs from immutable release")
    return archives


def verify_integrity(file, entry):
    with file.open("rb") as stream:
        integrity = "sha512-" + base64.b64encode(hashlib.file_digest(stream, "sha512").digest()).decode()
    if integrity != entry["integrity"] or file.stat().st_size != entry["bytes"]:
        raise ValueError(f"Archive differs from upstream contract: {file.name}")
