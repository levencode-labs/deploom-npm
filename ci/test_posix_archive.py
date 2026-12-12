import os
from pathlib import Path
import tarfile
import tempfile
import unittest

from posix_archive import pack


class PortableArchive(unittest.TestCase):
    def test_deterministic_headers_preserve_executables_and_links(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            runtime = root / "runtime"
            runtime.mkdir()
            binary = runtime / "python3.13"
            binary.write_bytes(b"fixture")
            binary.chmod(0o755)
            if os.name == "posix":
                (runtime / "python").symlink_to(binary.name)
            pack(runtime, root / "a.tar.gz")
            for item in (binary, runtime):
                os.utime(item, (123456789, 123456789))
            pack(runtime, root / "b.tar.gz")
            self.assertEqual((root / "a.tar.gz").read_bytes(), (root / "b.tar.gz").read_bytes())
            with tarfile.open(root / "a.tar.gz") as archive:
                member = archive.getmember("./python3.13")
                self.assertEqual(archive.extractfile(member).read(), b"fixture")
                self.assertEqual((member.uid, member.gid, member.mtime), (0, 0, 0))
                if os.name == "posix":
                    self.assertEqual(member.mode, 0o755)
                    link = archive.getmember("./python")
                    self.assertTrue(link.issym())
                    self.assertEqual(link.linkname, binary.name)
            binary.write_bytes(b"different")
            pack(runtime, root / "c.tar.gz")
            self.assertNotEqual((root / "a.tar.gz").read_bytes(), (root / "c.tar.gz").read_bytes())


if __name__ == "__main__":
    unittest.main()
