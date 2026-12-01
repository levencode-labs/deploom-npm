import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

import prepare_runtime as build


class RuntimePreparationTests(unittest.TestCase):
    def fixture(self, root):
        archive = root / "deploom-linux-x64-0.2.32.tgz"
        archive.write_bytes(b"qualified archive bytes")
        pin = build.candidate
        document = {"status": "PASS", "scope": "NONPUBLISHING_QUALIFICATION", "runtimeReleaseAccepted": False,
                    "npmCommit": "a" * 40, "npmVersion": pin.NPM_VERSION,
                    "runtime": {"mcpVersion": pin.MCP_VERSION, "mcpHead": pin.MCP_HEAD,
                                "coreVersion": "0.1.23", "coreHead": pin.CORE_HEAD,
                                "wheelSha256": pin.WHEEL_SHA, "coreContentSha256": pin.CORE_CONTENT_SHA,
                                "skillBundleSha256": pin.SKILL_SHA, "artifactId": pin.MCP_ARTIFACT,
                                "mcpRunId": pin.MCP_RUN, "artifactSha256": pin.ARCHIVE_SHA},
                    "archives": [{"target": target, "name": archive.name, "bytes": archive.stat().st_size,
                                  "sha256": pin.charge(archive)}
                                 for target in ("linux-x64", "linux-arm64", "darwin-arm64", "win32-x64")]}
        manifest = root / "acceptance.json"
        manifest.write_text(json.dumps(document))
        return archive, manifest, document

    def test_exact_accepted_archive_is_required(self):
        with tempfile.TemporaryDirectory() as work:
            archive, manifest, document = self.fixture(Path(work))
            accepted, row = build.accepted(manifest, "a" * 40, archive)
            self.assertEqual(accepted, document)
            self.assertEqual(row["target"], "linux-x64")
            archive.write_bytes(b"substituted archive")
            with self.assertRaisesRegex(ValueError, "retained bytes"):
                build.accepted(manifest, "a" * 40, archive)

    def test_other_source_or_runtime_or_incomplete_matrix_cannot_be_substituted(self):
        with tempfile.TemporaryDirectory() as work:
            archive, manifest, document = self.fixture(Path(work))
            with self.assertRaises(ValueError):
                build.accepted(manifest, "b" * 40, archive)
            original = json.dumps(document)
            for mutation in (lambda d: d["archives"].pop(),
                             lambda d: d["runtime"].update(mcpHead="b" * 40),
                             lambda d: d.update(runtimeReleaseAccepted=True)):
                altered = json.loads(original)
                mutation(altered)
                manifest.write_text(json.dumps(altered))
                with self.assertRaises(ValueError):
                    build.accepted(manifest, "a" * 40, archive)

    def test_archive_cannot_write_outside_its_new_directory(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            archive = root / "bad.tgz"
            with tarfile.open(archive, "w:gz") as stream:
                member = tarfile.TarInfo("../escape")
                member.size = 4
                stream.addfile(member, io.BytesIO(b"nope"))
            with self.assertRaises(ValueError):
                build.unpack(archive, root / "output")
            self.assertFalse((root / "escape").exists())

    def test_archive_link_cannot_point_to_an_outside_file(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            archive = root / "bad.tgz"
            with tarfile.open(archive, "w:gz") as stream:
                member = tarfile.TarInfo("link")
                member.type = tarfile.SYMTYPE
                member.linkname = "../../outside"
                stream.addfile(member)
            with self.assertRaises(tarfile.FilterError):
                build.unpack(archive, root / "output")


if __name__ == "__main__":
    unittest.main()
