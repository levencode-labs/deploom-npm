"""Verify the accepted DepLoom MCP release, then push only v0.2.36 if requested.

Use after npm 0.2.32 passes its installed readback. Requires Python 3.11+ and Git.
From a directory containing a clean clone named deploom-mcp, run
python -I -B DepLoom-Tag-mcp-0.2.36.zip --repo ./deploom-mcp
Add --push to publish the annotated tag and start Component release.
No checkout, version bump, new branch, force push or saved configuration change.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

REPO = "levencode-labs/deploom-mcp"
COMMIT = "435cd5be866336cc832aaa37163ba20cf8e58fff"
TREE = "6df2154c4f2f6bf32679687529a289b3cb3ea91f"
CORE = "d9f6e149994c9587fe4c375d9e801008bf93e69d"
MANIFEST = "60c1eeafe442d93a90e9b8e698ae954e17fe135c997e3baa222aa6132dee7a08"
VERSION = "0.2.36"
TAG = "v" + VERSION
REF = "refs/tags/" + TAG
MAIN = "refs/heads/main"
SKILL = "skills/deploom-upgrade/"
MESSAGE = "Release " + TAG
URL = re.compile(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                 + re.escape(REPO) + r"(?:\.git)?", re.ASCII | re.IGNORECASE)


class Stop(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Stop(reason)


def raw(*args, allowed=(0,), input_data=None):
    result = subprocess.run(["git", "--no-replace-objects", "--no-optional-locks", *args],
                            stdout=subprocess.PIPE, input=input_data, timeout=180)
    require(result.returncode in allowed, f"Git operation failed ({args[0]}, exit {result.returncode})")
    return result.stdout


def git(*args):
    return raw(*args).decode("utf-8", "surrogateescape").strip()


def check_origin():
    for mode in ([], ["--push"]):
        urls = raw("remote", "get-url", *mode, "--all", "origin").decode("utf-8").splitlines()
        require(len(urls) == 1 and URL.fullmatch(urls[0]), "Unexpected origin URL or multiple URLs")


def clean():
    require(not raw("status", "--porcelain=v1", "-z", "--untracked-files=all",
                    "--ignore-submodules=none"), "Use a clean checkout")


def remote():
    check_origin()
    output = git("ls-remote", "origin", MAIN, REF, REF + "^{}")
    rows = {}
    for line in output.splitlines():
        oid, name = line.split("\t")
        require(name in {MAIN, REF, REF + "^{}"} and name not in rows
                and re.fullmatch("[0-9a-f]{40}", oid), "Unexpected remote refs")
        rows[name] = oid
    require(rows.get(MAIN) == COMMIT, "Remote main changed. Requalify the new source.")
    require((REF in rows) == (REF + "^{}" in rows) and rows.get(REF + "^{}", COMMIT) == COMMIT,
            "Existing remote tag is not the accepted annotated release. Never replace it.")
    return rows


def ensure_object(oid, ref):
    # A stale checkout only needs the remote object. Do not update local branches,
    # tags, FETCH_HEAD or tracking refs, even with origin fetch/prune settings.
    query = (oid + "\n").encode()
    if raw("cat-file", "--batch-check=%(objectname)", input_data=query) != query:
        raw("fetch", "--no-prune", "--no-prune-tags", "--no-tags", "--no-recurse-submodules",
            "--no-write-fetch-head", "--no-auto-maintenance", "--refmap=", "origin", ref)
    raw("cat-file", "-e", oid)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inventory(files):
    return sha(json.dumps(files, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode())


def blob(path):
    return raw("cat-file", "blob", COMMIT + ":" + path)


def verify_source():
    require(git("cat-file", "-t", COMMIT) == "commit"
            and git("rev-parse", COMMIT + "^{tree}") == TREE, "Unexpected release tree")
    project = tomllib.loads(blob("pyproject.toml").decode())["project"]
    require((project["name"], project["version"]) == ("deploom-mcp", VERSION)
            and re.findall(rb'(?m)^__version__ = "([^"]+)"$', blob("src/deploom_mcp/__init__.py"))
            == [VERSION.encode()], "MCP version mismatch")
    require(git("ls-tree", COMMIT, "upstream/deploom").split() ==
            ["160000", "commit", CORE, "upstream/deploom"], "Bundled Core pin mismatch")
    data = blob("release-manifest.json")
    require(sha(data) == MANIFEST, "Unexpected release-manifest.json SHA-256")
    mf = json.loads(data)
    core = mf["core"]
    require(mf["mcpVersion"] == VERSION and core["revision"] == CORE
            and core["repository"] == "https://github.com/levencode-labs/deploom-core"
            and core["version"] == "0.1.23" and len(core["files"]) == 164
            and inventory(core["files"]) == core["contentSha256"], "Core manifest mismatch")
    require(sha(blob("contracts/upgrade-blueprint.schema.json")) == mf["schemaSha256"]
            and sha(blob("contracts/workspace-upgrade-blueprint.schema.json"))
            == mf["workspaceSchemaSha256"], "Blueprint schema mismatch")
    data = blob(SKILL + "contract.json")
    require(sha(data) == mf["skillManifestSha256"], "Skill contract hash mismatch")
    contract = json.loads(data)
    files = contract["files"]
    names = git("ls-tree", "-r", "--name-only", COMMIT, "--", SKILL).splitlines()
    require(contract["name"] == "deploom-upgrade" and len(files) == 13
            and contract["contractVersion"] == mf["skill"]["contractVersion"] == "2.0.34"
            and contract["bundleSha256"] == inventory(files) == mf["skill"]["bundleSha256"]
            and set(names) == {SKILL + path for path in [*files, "contract.json"]}
            and all(sha(blob(SKILL + path)) == digest for path, digest in files.items()),
            "Skill inventory mismatch")


def local_tag():
    result = raw("rev-parse", "--verify", "--quiet", REF, allowed=(0, 1))
    if not result:
        return None
    oid = result.decode("ascii").strip()
    require(re.fullmatch("[0-9a-f]{40}", oid), "Unexpected local tag object ID")
    return oid


def verify_tag(oid, *, publish):
    require(git("cat-file", "-t", oid) == "tag", "Expected an annotated tag")
    header, _, body = raw("cat-file", "tag", oid).partition(b"\n\n")
    lines = header.splitlines()
    require(len(lines) == 4 and lines[:3] == [b"object " + COMMIT.encode(), b"type commit",
            b"tag " + TAG.encode()] and lines[3].startswith(b"tagger "), "Tag identity mismatch")
    if publish:
        expected = (MESSAGE + "\n").encode()
        if body != expected:
            require(body.startswith(expected + b"-----BEGIN "), "Unexpected local annotation")
            raw("verify-tag", oid)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--repo", type=Path, required=True, help="Root of the clean deploom-mcp clone")
    parser.add_argument("--push", action="store_true", help="Create or resume only the accepted tag")
    args = parser.parse_args()
    require(not set(os.environ).intersection({"GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE",
            "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE"}), "Use a normal Git shell")
    os.chdir(args.repo)
    require(git("rev-parse", "--is-inside-work-tree") == "true" and not git("rev-parse", "--show-prefix"),
            "Select the root of the deploom-mcp working tree")
    check_origin()
    clean()
    before = remote()
    ensure_object(COMMIT, MAIN)
    verify_source()
    print("SOURCE VERIFIED", REPO, TAG, COMMIT, "Core", CORE, "Skill 2.0.34", flush=True)
    local = local_tag()
    if REF in before:
        require(local in (None, before[REF]), "Existing local and remote tags differ")
        ensure_object(before[REF], REF)
        verify_tag(before[REF], publish=False)
        require(remote() == before, "Remote changed during verification")
        print("ALREADY PRESENT", before[REF], "check Component release", REPO, TAG, COMMIT)
        return
    if local:
        verify_tag(local, publish=True)
        print("VERIFIED LOCAL TAG", local)
    if not args.push:
        print("PREFLIGHT ONLY. No tag created or pushed.")
        return
    clean()
    if local is None:
        raw("tag", "-a", TAG, COMMIT, "-m", MESSAGE)
        local = local_tag()
        require(local, "New tag unavailable")
    verify_tag(local, publish=True)
    require(remote() == before and local_tag() == local, "Refs changed. Inspect before retrying.")
    # A single source object and a single, non-forced destination. Preserve Git hooks.
    raw("-c", "remote.origin.mirror=false", "-c", "push.pushOption=",
        "push", "--no-follow-tags", "--recurse-submodules=no", "origin", local + ":" + REF)
    after = remote()
    require(after.get(REF) == local and after.get(REF + "^{}") == COMMIT,
            "Remote publication unconfirmed. Inspect the remote tag before retrying.")
    print("TAG VERIFIED", local, "check Component release", REPO, TAG, COMMIT)
    print("https://github.com/" + REPO + "/actions/workflows/release.yml")


if __name__ == "__main__":
    try:
        main()
    except (Stop, OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
        sys.exit(f"STOP: {exc}. Inspect the tag and release workflow before retrying.")
