"""Fail closed unless the imported runtime is the exact installed release wheel.

This is an acceptance helper, not an installer. It never edits sys.path, installs
anything or contacts the network. A source checkout is deliberately insufficient.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re

STAGE_A = {
    "version": "0.2.34",
    "commit": "0c990137e3b713f944cd7a053f04d0e8470af337",
    "coreRevision": "8c65fc7311062169d1b1e058c5463a39efaed3d9",
}


# Admit only independently verified, published hash-pinned assets.
# Keep historical Stage A intact; a candidate artifact is never an entry.
PUBLISHED_RELEASES = {
    STAGE_A["version"]: {
        **STAGE_A,
        "sha256": "38bf385854cedb97734d5f86d38803d2bba49ce106a1e36d3bded2b89cabc5ad",
    },
    "0.2.35": {
        "version": "0.2.35",
        "commit": "3cca15d1aa968464182fdd6efa172796eb92e873",
        "coreRevision": "c82cc9ff459960f8e814516ef90a262243df32d6",
        "sha256": "b5f0d55a716e61e16b9a765f28ee52f32c54cf882abb4cc97e1a42e50c947269",
    },
    "0.2.36": {
        "version": "0.2.36",
        "commit": "435cd5be866336cc832aaa37163ba20cf8e58fff",
        "coreRevision": "d9f6e149994c9587fe4c375d9e801008bf93e69d",
        "sha256": "762b090387d148fe5b3f547eeb940a642ed6a6a2a90348f727bab62695d31934",
    },
    "0.2.37": {
        "version": "0.2.37",
        "commit": "964053a80cb96a47b34cf64ec2ba745ac005dbf2",
        "coreRevision": "d9f6e149994c9587fe4c375d9e801008bf93e69d",
        "sha256": "139577318ac07050be3d9ce4b64caf222ba52bb966f3224f9aea373e092fc590",
    },
    "0.2.38": {
        "version": "0.2.38",
        "commit": "c25cb23d8a8fa105f9a6c6be68c31b7788e013fe",
        "coreRevision": "d9f6e149994c9587fe4c375d9e801008bf93e69d",
        "sha256": "6b573b1d67560ed47f593acd5d17b0f382058f64302c427ec06a5469571d0383",
    },
    "0.2.39": {
        "version": "0.2.39",
        "commit": "ebe81631b3f077786aabcd976e970bbe36b423a9",
        "coreRevision": "48161ef87d02e06020d89595ec38397b4335a3a0",
        "sha256": "d09e05533e73e84d0c10214c4aebba536c4b5b1e2df06ec0f096a8da085355fa",
    },
    "0.2.40": {
        "version": "0.2.40",
        "commit": "f6fc64afb8caf31f6dd45de27cf5658234ffda7b",
        "coreRevision": "06b2dfa2662ddf1f2846adebfb7313c59623abdf",
        "sha256": "b8f8633e2660b7648ed021a740d349f9cc86f6d5e155e17b280740d65550d7db",
    },
    "0.2.41": {
        "version": "0.2.41",
        "commit": "f84f01c4442570c4cab802280f1ac2899d813357",
        "coreRevision": "06b2dfa2662ddf1f2846adebfb7313c59623abdf",
        "sha256": "075be99115949b906b0850152cd5c30dd511c5faae502d8406c6b476019b7cb9",
    },
    "0.2.42": {
        "version": "0.2.42",
        "commit": "8f60c7bc2588b70dd5841ecfdf6c3a0a2e9fbf3d",
        "coreRevision": "06b2dfa2662ddf1f2846adebfb7313c59623abdf",
        "sha256": "fbf93b05008b858fe59da0f4d6ecd483449fe2da60dc3cbba3098c2ba67735a9",
    },
    "0.2.43": {
        "version": "0.2.43",
        "commit": "d10d5c008c337b9d3fedfa752612cb8084a57532",
        "coreRevision": "0a276fa5453b5fc760e2cae8a0678c8ac7f6eb24",
        "sha256": "60b3eb3c68b8072fa8feaf29e8e5f857f6382bf52e34c4f39bda8441ab6a5b7b",
    },
    "0.2.44": {
        "version": "0.2.44",
        "commit": "8cbf2b54b9fce4bc9a5b0edc0c6c443783410d35",
        "coreRevision": "acae4bf3382777e6b04407efe50aa0fe9a37f60e",
        "sha256": "4d6746ec9c731510ca7ae2d1f430f7887e2a80bad42264834b8283f428e19e4c",
    },
    "0.2.45": {
        "version": "0.2.45",
        "commit": "18e08936cf2865e85140ea51a7a3b69bd8183a27",
        "coreRevision": "acae4bf3382777e6b04407efe50aa0fe9a37f60e",
        "sha256": "a940df8f06b454ea59e2898f0afb79c7921e0d08ddc0deab959ea3917651806c",
    },
    "0.2.46": {
        "version": "0.2.46",
        "commit": "cf8e57f3fab3f5136c69303fae7c2c4b61996016",
        "coreRevision": "acae4bf3382777e6b04407efe50aa0fe9a37f60e",
        "sha256": "4d6504eb331e6b9fa7ecd64dd22c41ec0c6f8461918c4ca50f70cbd360e248e3",
    },
    "0.2.47": {
        "version": "0.2.47",
        "commit": "70f63dbc3170c22ef5137815fcc7c0d762efb6cd",
        "coreRevision": "acae4bf3382777e6b04407efe50aa0fe9a37f60e",
        "sha256": "7dd3ba81db1a22145622b114a011aff499be171b739b9a027971cff892fb842f",
    },
    "0.2.48": {
        "version": "0.2.48",
        "commit": "e750eb2c9d3104acdb0c4b5640f77a7036ec6aec",
        "coreRevision": "acae4bf3382777e6b04407efe50aa0fe9a37f60e",
        "sha256": "7f0a16c6a8385caf230e65bf5b037c3ca353f327510831cb7fdc51dd65602bbc",
    },
    "0.2.49": {
        "version": "0.2.49",
        "commit": "75abb8527e1de41410767909af4e3153693d287c",
        "coreRevision": "acae4bf3382777e6b04407efe50aa0fe9a37f60e",
        "sha256": "bb6990c2f58684016018e8e93165bf7c156a3d61e4861879fff04ea7c767177d",
    },
    "0.2.50": {
        "version": "0.2.50",
        "commit": "b3812f1c16e5d58e307db2cd9cb3ac6c4c762826",
        "coreRevision": "acae4bf3382777e6b04407efe50aa0fe9a37f60e",
        "sha256": "76efbcfa2186c7c2393dfdc154a3e71de8791d949bba9e8725d24037bb8ec90b",
    },
    "0.2.51": {
        "version": "0.2.51",
        "commit": "61ca0eb3b7f2902845456ddacf2523ed9d13987d",
        "coreRevision": "acae4bf3382777e6b04407efe50aa0fe9a37f60e",
        "sha256": "2ea2ee73f445a4dea0be3687cc8fc0bbeacc133e1f06bb588b501c868c199c14",
    },
    "0.2.52": {
        "version": "0.2.52",
        "commit": "a0df5dd0d6447283fc31199f3b6cb631988b4494",
        "coreRevision": "acae4bf3382777e6b04407efe50aa0fe9a37f60e",
        "sha256": "1a281e5bbec5b1f599c9618d1a302e046ee7e7480171f05821f69e236199b4c9",
    },
    "0.2.53": {
        "version": "0.2.53",
        "commit": "299f9b15a938f0c921234ddda370056362677d6b",
        "coreRevision": "acae4bf3382777e6b04407efe50aa0fe9a37f60e",
        "sha256": "cc03a9894a8d9c333880c1347840a47477aabcc466d00b1abec98a0515f6d735",
    },
    "0.2.54": {
        "version": "0.2.54",
        "commit": "cfb15ef75d4b9664ff5aaead319c6f829b56cfa3",
        "coreRevision": "acae4bf3382777e6b04407efe50aa0fe9a37f60e",
        "sha256": "4e740a11beeee7afb65d38ea2f397a0aa0c6d7a345eff7ad51a3168ac97a1da0",
    },
}


def validate_lock(lock):
    version = lock.get("version") if isinstance(lock, dict) else None
    release = PUBLISHED_RELEASES.get(version) if isinstance(version, str) else None
    if release is None or any(lock.get(key) != value for key, value in release.items()):
        raise ValueError("PUBLISHED_RELEASE_LOCK_NOT_READY")
    version = release["version"]
    expected = ("https://github.com/levencode-labs/deploom-mcp/releases/download/"
                f"v{version}/deploom_mcp-{version}-py3-none-any.whl")
    if (lock.get("repository") != "levencode-labs/deploom-mcp"
            or lock.get("tag") != f"v{version}" or lock.get("url") != expected
            or not re.fullmatch(r"[0-9a-f]{64}", str(lock.get("sha256", "")))):
        raise ValueError("PUBLISHED_RELEASE_LOCK_INVALID")
    return lock


def verify_direct_url(direct, lock):
    if not isinstance(direct, dict) or direct.get("url") != lock["url"] or "dir_info" in direct:
        raise ValueError("PUBLISHED_WHEEL_INSTALL_REQUIRED")
    archive = direct.get("archive_info", {})
    if not isinstance(archive, dict):
        raise ValueError("INSTALLED_WHEEL_ORIGIN_HASH_MISMATCH")
    hashes = archive.get("hashes", {})
    if (not isinstance(hashes, dict)
            or ("sha256" in hashes and hashes["sha256"] != lock["sha256"])
            or ("hash" in archive and archive["hash"] != "sha256=" + lock["sha256"])
            or not (hashes.get("sha256") == lock["sha256"]
                    or archive.get("hash") == "sha256=" + lock["sha256"])):
        raise ValueError("INSTALLED_WHEEL_ORIGIN_HASH_MISMATCH")


def check_installed(lock_file):
    lock = validate_lock(json.loads(Path(lock_file).read_bytes()))
    if os.environ.get("PYTHONPATH"):
        raise ValueError("PYTHONPATH_FORBIDDEN_IN_INSTALLED_RELEASE_GATE")
    import deploom_mcp
    from deploom_mcp.distribution import resolve_core_dir, release_manifest_path
    distribution = importlib.metadata.distribution("deploom-mcp")
    package = Path(deploom_mcp.__file__).resolve().parent
    installed = Path(distribution.locate_file("deploom_mcp")).resolve()
    if package != installed or package.parent.name not in {"site-packages", "dist-packages"}:
        raise ValueError("IMPORTED_RUNTIME_IS_NOT_INSTALLED_DISTRIBUTION")
    if distribution.version != lock["version"] or deploom_mcp.__version__ != lock["version"]:
        raise ValueError("INSTALLED_MCP_VERSION_MISMATCH")
    direct = distribution.read_text("direct_url.json")
    if not direct:
        raise ValueError("INSTALLED_WHEEL_ORIGIN_MISSING")
    verify_direct_url(json.loads(direct), lock)
    files = list(distribution.files or [])
    if not files:
        raise ValueError("INSTALLED_WHEEL_RECORD_MISSING")
    verified = 0
    for entry in files:
        # The entry-point launchers are generated by pip; validate all original
        # package and metadata payloads with their installed wheel RECORD.
        if not str(entry).startswith(("deploom_mcp/", "deploom_mcp-")) or entry.hash is None:
            continue
        target = Path(distribution.locate_file(entry)).resolve()
        if not target.is_relative_to(package.parent) or entry.hash.mode != "sha256":
            raise ValueError("INSTALLED_WHEEL_RECORD_INVALID")
        raw = target.read_bytes()
        actual = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
        if actual != entry.hash.value or (entry.size is not None and len(raw) != entry.size):
            raise ValueError("INSTALLED_WHEEL_PAYLOAD_CHANGED")
        verified += 1
    if verified == 0:
        raise ValueError("INSTALLED_WHEEL_RECORD_EMPTY")
    core = resolve_core_dir().resolve()
    manifest_path = release_manifest_path().resolve()
    if core != package / "_core" or manifest_path != package / "resources/release-manifest.json":
        raise ValueError("BUNDLED_INSTALLED_CORE_REQUIRED")
    manifest = json.loads(manifest_path.read_bytes())
    if manifest.get("mcpVersion") != lock["version"] or manifest.get("core", {}).get("revision") != lock["coreRevision"]:
        raise ValueError("INSTALLED_CORE_PIN_MISMATCH")
    files = manifest["core"].get("files")
    if (not isinstance(files, dict) or not {"VERSION", "dependency_live_roadmap_generator.py"} <= set(files)
            or len(files) > 4096):
        raise ValueError("INSTALLED_CORE_INVENTORY_INVALID")
    inventory = json.dumps(files, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    if hashlib.sha256(inventory).hexdigest() != manifest["core"].get("contentSha256"):
        raise ValueError("INSTALLED_CORE_INVENTORY_INVALID")
    for name, expected in files.items():
        target = (core / name).resolve()
        if not target.is_relative_to(core) or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError("INSTALLED_CORE_PAYLOAD_CHANGED")
    return {
        "status": "EXACT_PUBLISHED_WHEEL_INSTALLED", "mcpVersion": distribution.version,
        "mcpCommit": lock["commit"], "coreRevision": lock["coreRevision"],
        "wheelUrl": lock["url"], "wheelSha256": lock["sha256"],
        "installedRecordFilesVerified": verified,
        "coreFilesVerified": len(files),
        "runtimeOrigin": "installed-published-wheel", "sourceImportsAllowed": False,
    }
