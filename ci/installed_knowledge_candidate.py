"""Verify one accepted, installed CI wheel for the knowledge data gate only.

The historical published-wheel gate is deliberately independent. This reader
lets signed freshness be deployed before an ordinary runtime starts requiring
it; it does not qualify or publish a new runtime release.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def accepted_artifact():
    path = ROOT / "ci/knowledge_reader_inputs.py"
    spec = importlib.util.spec_from_file_location("accepted_knowledge_reader", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify_origin(direct, wheel, digest):
    if (not isinstance(direct, dict) or direct.get("url") != wheel.resolve().as_uri()
            or "dir_info" in direct):
        raise ValueError("QUALIFIED_KNOWLEDGE_WHEEL_INSTALL_REQUIRED")
    archive = direct.get("archive_info")
    if not isinstance(archive, dict):
        raise ValueError("QUALIFIED_KNOWLEDGE_WHEEL_HASH_MISSING")
    hashes = archive.get("hashes", {})
    if (not isinstance(hashes, dict)
            or ("sha256" in hashes and hashes["sha256"] != digest)
            or ("hash" in archive and archive["hash"] != "sha256=" + digest)
            or not (hashes.get("sha256") == digest or archive.get("hash") == "sha256=" + digest)):
        raise ValueError("QUALIFIED_KNOWLEDGE_WHEEL_HASH_MISMATCH")


def verify_payload(wheel, installed_root, version):
    """Compare installed bytes to the independently pinned archive, not a mutable RECORD."""
    count = 0
    metadata = f"deploom_mcp-{version}.dist-info/"
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("QUALIFIED_KNOWLEDGE_WHEEL_DUPLICATE_MEMBER")
        for name in names:
            path = PurePosixPath(name)
            if (path.is_absolute() or ".." in path.parts
                    or not name.startswith(("deploom_mcp/", metadata))):
                raise ValueError("QUALIFIED_KNOWLEDGE_WHEEL_MEMBER_INVALID")
            if name.endswith("/") or name == metadata + "RECORD":
                continue  # pip adds entry points and direct_url.json to RECORD.
            target = (installed_root / name).resolve()
            if not target.is_relative_to(installed_root) or target.read_bytes() != archive.read(name):
                raise ValueError("QUALIFIED_KNOWLEDGE_WHEEL_PAYLOAD_CHANGED")
            count += 1
    if not count:
        raise ValueError("QUALIFIED_KNOWLEDGE_WHEEL_EMPTY")
    return count


def check_installed_candidate(wheel):
    wheel = Path(wheel).resolve()
    if os.environ.get("PYTHONPATH"):
        raise ValueError("PYTHONPATH_FORBIDDEN_IN_KNOWLEDGE_DATA_GATE")
    pins = accepted_artifact()
    identity = pins.verify_wheel(wheel)
    import deploom_mcp
    from deploom_mcp.distribution import resolve_core_dir, release_manifest_path
    distribution = importlib.metadata.distribution("deploom-mcp")
    package = Path(deploom_mcp.__file__).resolve().parent
    installed = Path(distribution.locate_file("deploom_mcp")).resolve()
    if (package != installed or package.parent.name not in {"site-packages", "dist-packages"}
            or distribution.version != pins.MCP_VERSION or deploom_mcp.__version__ != pins.MCP_VERSION):
        raise ValueError("QUALIFIED_KNOWLEDGE_READER_NOT_INSTALLED")
    direct = distribution.read_text("direct_url.json")
    if not direct:
        raise ValueError("QUALIFIED_KNOWLEDGE_WHEEL_ORIGIN_MISSING")
    verify_origin(json.loads(direct), wheel, pins.WHEEL_SHA)
    count = verify_payload(wheel, package.parent, pins.MCP_VERSION)
    if (resolve_core_dir().resolve() != package / "_core"
            or release_manifest_path().resolve() != package / "resources/release-manifest.json"):
        raise ValueError("QUALIFIED_KNOWLEDGE_BUNDLED_CORE_REQUIRED")
    return {**identity, "status": "EXACT_QUALIFIED_CI_WHEEL_INSTALLED",
            "scope": "KNOWLEDGE_DATA_GATE_ONLY", "runtimeReleaseAccepted": False,
            "sourceImportsAllowed": False, "installedArchiveFilesVerified": count,
            "mcpRunId": pins.MCP_RUN, "artifactId": pins.MCP_ARTIFACT,
            "artifactSha256": pins.ARCHIVE_SHA}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = check_installed_candidate(args.wheel)
    args.output.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, sort_keys=True))
