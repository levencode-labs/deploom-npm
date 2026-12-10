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

import describe_release

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "ci/mcp-release.json").read_bytes())
VERSION = json.loads((ROOT / "package.json").read_bytes())["version"]
PACKAGE = {"name": "@levencode/deploom", "version": VERSION}
REQUIREMENTS = (ROOT / "bin/posix-requirements.txt").read_bytes().replace(b"\r\n", b"\n")
TARGETS = ("linux-x64", "linux-arm64", "darwin-arm64")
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

    def windows_package(self, requirements=REQUIREMENTS):
        runtime = dict(cliVersion=VERSION, mcpWheelSha256=LOCK["sha256"], mcpVersion=LOCK["version"],
                       coreRevision=LOCK["coreRevision"], coreVersion="fixture", skill={},
                       python={}, solverSha256={}, blueprintSchemaVersion=1)
        files = [("package/runtime/Lib/site-packages/deploom_mcp/" + name, data) for name, data in PAYLOAD]
        self.archive.write_bytes(tgz(files + [
            ("package/package.json", PACKAGE), ("package/runtime-manifest.json", runtime),
            ("package/bin/posix-requirements.txt", requirements.replace(b"\n", b"\r\n")),
        ]))

    def native_package(self, target="linux-x64", *, files=PAYLOAD, origins=(DIRECT,), requirements=REQUIREMENTS):
        entries = [(SITE + "deploom_mcp/" + name, data) for name, data in files]
        portable = tgz(entries + [(ORIGIN, record) for record in origins])
        # Even the tampered packages have internally consistent runtime digests.
        receipt = dict(target=target, version=VERSION, sha256=hashlib.sha256(portable).hexdigest())
        system, cpu = target.split("-")
        (self.native / f"deploom-{target}-{VERSION}.tgz").write_bytes(tgz([
            ("package/package.json", dict(PACKAGE, os=[system], cpu=[cpu])),
            ("package/bin/posix-requirements.txt", requirements), ("package/posix-offline.json", receipt),
            ("package/portable-runtime.tar.gz", portable),
        ]))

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
        self.assertEqual(result["mcp"], LOCK)
        self.assertEqual([row["platform"] for row in result["platformArchives"]], list(TARGETS))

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


if __name__ == "__main__":
    unittest.main()
