"""Exercise the release contract offline with tiny, independently packed runtimes."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import describe_release
from installed_release_guard import PUBLISHED_RELEASES
from prepare_security_scan import PLATFORM_SETS, check_report, prepare
from published_release_checks import archive_entries

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "ci/mcp-release.json").read_bytes())
VERSION = json.loads((ROOT / "package.json").read_bytes())["version"]
PACKAGE = {"name": "@levencode/deploom", "version": VERSION}
REQUIREMENTS = (ROOT / "bin/posix-requirements.txt").read_bytes().replace(b"\r\n", b"\n")
TARGETS = ("linux-x64", "linux-arm64")
PAYLOAD = [("__init__.py", b""), ("resources/release-manifest.json", b"{}"),
           ("_core/VERSION", b"fixture"), ("server.py", b"original")]
SITE = "./lib/python3.13/site-packages/"
ORIGIN = SITE + f'deploom_mcp-{LOCK["version"]}.dist-info/direct_url.json'
DIRECT = {"url": LOCK["url"], "archive_info": {"hashes": {"sha256": LOCK["sha256"]}}}


def tgz(entries):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as archive:
        for name, value in entries:
            raw = value if isinstance(value, bytes) else json.dumps(value).encode()
            member = tarfile.TarInfo(name)
            member.size = len(raw)
            archive.addfile(member, io.BytesIO(raw))
    return data.getvalue()


class DescribeReleaseTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        self.output = root / "upstream.json"
        self.lock = root / "mcp-release.json"
        self.lock.write_text(json.dumps(LOCK))
        self.archive = root / f"levencode-deploom-{VERSION}.tgz"
        self.native = root / "native"
        self.native.mkdir()
        self.windows_package()
        for target in TARGETS:
            self.native_package(target)

    def windows_package(self, requirements=REQUIREMENTS, *, systems=("win32", "linux")):
        runtime = dict(cliVersion=VERSION, mcpWheelSha256=LOCK["sha256"], mcpVersion=LOCK["version"],
                       coreRevision=LOCK["coreRevision"], coreVersion="fixture", skill={},
                       python={}, solverSha256={}, blueprintSchemaVersion=1)
        files = [("package/runtime/Lib/site-packages/deploom_mcp/" + name, data) for name, data in PAYLOAD]
        self.archive.write_bytes(tgz(files + [
            ("package/package.json", dict(PACKAGE, os=list(systems))), ("package/runtime-manifest.json", runtime),
            ("package/bin/posix-requirements.txt", requirements.replace(b"\n", b"\r\n")),
        ]))

    def native_package(self, target="linux-x64", *, files=PAYLOAD, origins=(DIRECT,), requirements=REQUIREMENTS):
        entries = [(SITE + "deploom_mcp/" + name, data) for name, data in files]
        portable = tgz(entries + [(ORIGIN, record) for record in origins])
        # Even the tampered packages have internally consistent runtime digests.
        receipt = dict(target=target, version=VERSION, sha256=hashlib.sha256(portable).hexdigest())
        system, cpu = target.split("-")
        path = self.native / f"deploom-{target}-{VERSION}.tgz"
        path.write_bytes(tgz([
            ("package/package.json", dict(PACKAGE, os=[system], cpu=[cpu])),
            ("package/bin/posix-requirements.txt", requirements), ("package/posix-offline.json", receipt),
            ("package/portable-runtime.tar.gz", portable),
        ]))
        return path

    def describe(self):
        argv = ["describe_release.py", str(self.archive), str(self.lock), str(self.output), str(self.native)]
        with patch.object(sys, "argv", argv), patch.dict(os.environ, GITHUB_SHA="b" * 40,
                                                       GITHUB_REF_NAME="npm-v" + VERSION):
            describe_release.main()

    def rejected(self, reason):
        with self.assertRaisesRegex(ValueError, reason):
            self.describe()
        self.assertFalse(self.output.exists())

    def test_matching_archives_and_crlf_bootstrap(self):
        self.describe()
        result = json.loads(self.output.read_bytes())
        self.assertEqual(result["schema"], 2)
        self.assertEqual(result["mcp"], LOCK)
        self.assertEqual([row["platform"] for row in result["platformArchives"]], list(TARGETS))

    def test_primary_package_and_release_archive_list_exclude_macos(self):
        self.windows_package(systems=("win32", "linux", "darwin"))
        self.rejected("Package identity")
        self.windows_package()
        self.native_package("darwin-arm64")
        self.rejected("Unexpected native archive")

    def test_manual_macos_requires_exact_wheel_payload_and_origin(self):
        wheel = self.native / "mcp-release.whl"
        with zipfile.ZipFile(wheel, "w") as archive:
            for name, data in PAYLOAD:
                archive.writestr("deploom_mcp/" + name, data)
        wheel_sha = hashlib.sha256(wheel.read_bytes()).hexdigest()
        lock = dict(LOCK, sha256=wheel_sha)
        approval = dict(PUBLISHED_RELEASES[lock["version"]], sha256=wheel_sha)
        requirements = REQUIREMENTS.replace(LOCK["sha256"].encode(), wheel_sha.encode())
        direct = dict(DIRECT, archive_info={"hashes": {"sha256": wheel_sha}})

        with patch.dict(PUBLISHED_RELEASES, {lock["version"]: approval}):
            archive = self.native_package("darwin-arm64", requirements=requirements, origins=[direct])
            describe_release.verify_macos_archive(archive, wheel, lock, VERSION)

            for changes, error in [
                ({"requirements": REQUIREMENTS}, "POSIX requirements"),
                ({"origins": []}, "Missing pip origin"),
                ({"origins": [DIRECT]}, "ORIGIN_HASH_MISMATCH"),
                ({"files": PAYLOAD[:-1] + [("server.py", b"changed")]}, "payload differs"),
            ]:
                with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                    args = {"requirements": requirements, "origins": [direct], **changes}
                    describe_release.verify_macos_archive(self.native_package("darwin-arm64", **args), wheel, lock, VERSION)

            archive = self.native_package("darwin-arm64", requirements=requirements, origins=[direct])
            wheel.write_bytes(wheel.read_bytes() + b"changed")
            with self.assertRaisesRegex(ValueError, "Different MCP release wheel"):
                describe_release.verify_macos_archive(archive, wheel, lock, VERSION)

    def test_public_readback_requires_v2_platforms_and_preserves_legacy_releases(self):
        self.describe()
        manifest = json.loads(self.output.read_bytes())
        linux = manifest["platformArchives"]
        mac = {"platform": "darwin-arm64", "tarball": f"deploom-darwin-arm64-{VERSION}.tgz"}

        def releases(data):
            assets = [data["tarball"], *(row["tarball"] for row in data["platformArchives"]), "upstream.json"]
            return archive_entries(data, VERSION, assets)

        self.assertEqual(len(releases(manifest)), 3)
        self.assertEqual(len(releases(dict(manifest, schema=1, platformArchives=[*linux, mac]))), 4)
        self.assertEqual(len(releases(dict(manifest, schema=1, platformArchives=[]))), 1)
        for rows in [linux[:1], [linux[0], mac], [*linux, linux[0]], [*linux, mac]]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                releases(dict(manifest, platformArchives=rows))

    def test_unreviewed_source_rejected_before_writing_contract(self):
        self.lock.write_text(json.dumps(dict(LOCK, commit="f" * 40)))
        self.rejected("PUBLISHED_RELEASE_LOCK_NOT_READY")

    def test_bootstrap_must_contain_one_exact_pin_in_each_package(self):
        self.windows_package(REQUIREMENTS.replace(LOCK["sha256"].encode(), b"0" * 64))
        self.rejected("POSIX requirements")
        self.windows_package()
        for invalid in (b"", REQUIREMENTS + b"DepLoom_MCP==0.0.1\n", REQUIREMENTS + REQUIREMENTS):
            with self.subTest(size=len(invalid)):
                self.native_package(requirements=invalid)
                self.rejected("POSIX requirements")

    def test_missing_duplicate_or_untrusted_pip_origin(self):
        for origins, error in [
            ([], "Missing pip origin"), ([DIRECT, DIRECT], "duplicate pip origin"),
            ([dict(DIRECT, url="file:///local.whl")], "PUBLISHED_WHEEL_INSTALL_REQUIRED"),
            ([dict(DIRECT, archive_info={"hash": "sha256=" + "a" * 64})], "ORIGIN_HASH_MISMATCH"),
        ]:
            with self.subTest(reason=error):
                self.native_package(origins=origins)
                self.rejected(error)

    def test_each_native_runtime_must_match_windows_bytes(self):
        for target in TARGETS:
            with self.subTest(target=target):
                self.native_package(target, files=PAYLOAD[:-1] + [("server.py", b"changed")])
                self.rejected("payload differs")
                self.native_package(target)

    def test_missing_extra_and_duplicate_files(self):
        for files, error in [
            (PAYLOAD[1:], "Incomplete MCP payload"), (PAYLOAD[:-1], "payload differs"),
            (PAYLOAD + [("extra.py", b"")], "payload differs"), (PAYLOAD + PAYLOAD, "duplicate bundled MCP"),
        ]:
            with self.subTest(reason=error, files=len(files)):
                self.native_package(files=files)
                self.rejected(error)


class ArchiveScanTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def inputs(self, name, targets):
        archives = self.root / name
        archives.mkdir()
        for target in targets:
            system, cpu = target.split("-")
            metadata = f"lib/deploom_mcp-{LOCK['version']}.dist-info/METADATA"
            package = ("package/package.json", dict(PACKAGE, os=[system], cpu=[cpu]))
            vendored = ("package/vendor/jsonc-parser/package.json", {"name": "jsonc-parser", "version": "3.3.1"})
            distribution = f"Name: deploom_mcp\nVersion: {LOCK['version']}\n".encode()
            runtime = ("package/" + metadata, distribution) if system == "win32" else (
                "package/portable-runtime.tar.gz", tgz([(metadata, distribution)]))
            (archives / f"archive-{target}.tgz").write_bytes(tgz([package, vendored, runtime]))
        return archives

    def test_exact_release_and_manual_platform_scopes(self):
        for scope, targets in PLATFORM_SETS.items():
            archives = self.inputs(scope, targets)
            output = self.root / ("scan-" + scope)
            prepare(archives, output, targets)
            inventory = json.loads((output / "scan-inventory.json").read_bytes())
            self.assertEqual(len(inventory), len(targets))
            results = [
                {"Target": directory + "/scan-inventory/" + lock,
                 "Packages": [{"Name": name, "Version": version} for name, version in packages]}
                for directory, locks in inventory.items() for lock, packages in locks.items()
            ]
            report = self.root / (scope + ".json")
            report.write_text(json.dumps({"Results": results}))
            check_report(output, report, targets)
            report.write_text(json.dumps({"Results": results[1:]}))
            with self.assertRaisesRegex(ValueError, "Missing or ambiguous scanner inventory"):
                check_report(output, report, targets)
            other_scope = PLATFORM_SETS["legacy" if scope != "legacy" else "release"]
            with self.assertRaisesRegex(ValueError, "Expected inventories"):
                check_report(output, report, other_scope)
            with self.assertRaisesRegex(ValueError, "Incomplete scan"):
                prepare(archives, self.root / ("wrong-" + scope), other_scope)


if __name__ == "__main__":
    unittest.main()
