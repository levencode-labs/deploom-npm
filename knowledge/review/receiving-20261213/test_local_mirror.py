"""Synthetic policy and freeze controls only. No access to private projects, Git or registries."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import local_mirror as mirror


class LocalMirrorTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket.getaddrinfo", "socket.socket.connect", "subprocess.Popen"):
            guard = patch(name, side_effect=AssertionError("Unexpected external operation"))
            guard.start()
            self.addCleanup(guard.stop)

    def check(self, manifest, names=()):
        rows = mirror.extra_checks(manifest, names)
        self.assertTrue(all(row["state"] == "UNKNOWN" and row["next"] for row in rows))
        self.assertNotIn("opaque-canary", json.dumps(rows))
        self.assertNotIn("invalid.example", json.dumps(rows))
        checks = {row["reason"]: row["next"].lower() for row in rows}
        self.assertIn("nexus", checks["MIRROR_PARITY"])
        self.assertIn("integrity", checks["MIRROR_PARITY"])
        return checks

    def test_mirror_route_and_scope(self):
        m = {"publishConfig": {"registry": "https://opaque-canary@invalid.example/npm/"}}
        self.assertEqual({"MIRROR_PARITY"}, set(self.check(m, ["react"])))
        self.assertIn("authorization", self.check(m, ["@sample/tool"])["SCOPE_ROUTE"])
        self.assertEqual({"MIRROR_PARITY"}, set(self.check(m, ["@invalid.example/name:opaque-canary"])))

    def test_compiler_renderer_and_git_are_independent(self):
        for spec in ("git+https://opaque-canary@invalid.example/tool.git#v1",
                     "ssh://invalid.example/tool.git", "git@invalid.example:demo/tool.git",
                     "github:demo/opaque-canary#branch", "demo/opaque-canary#main"):
            with self.subTest(scheme=spec.partition(":")[0]):
                checks = self.check({"dependencies": {"react": "18.3.1", "react-dom": "18.3.1"},
                                     "devDependencies": {"typescript": "5.7.3", "tool": spec}})
                self.assertIn("commit", checks["GIT_REVISION"])
                self.assertIn("tsconfig", checks["RENDERER_AND_COMPILER"])
                self.assertIn("render", checks["RENDERER_AND_COMPILER"])

    def test_overrides_and_resolutions(self):
        selector = {"**/react": "opaque-canary"}
        for policy in ({"resolutions": selector}, {"overrides": selector}, {"pnpm": {"overrides": selector}}):
            with self.subTest(field=next(iter(policy))):
                checks = self.check(policy)
                self.assertIn("owner", checks["RESOLUTION_POLICY"])
                self.assertIn("peer", checks["RESOLUTION_POLICY"])

    def test_incomplete_synthetic_cohort_never_qualifies(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder).resolve()
            self.assertEqual({"local-000": path}, mirror.repositories([path]))
            with self.assertRaises(ValueError):
                mirror.repositories([path, path / "."])
            args = SimpleNamespace(repos=[path], output=path / "sample.json")
            output = io.StringIO()
            with patch.object(mirror, "Source") as source, patch.object(mirror, "git", return_value=b"f"*40):
                source.return_value.candidates.return_value = []
                with contextlib.redirect_stdout(output), self.assertRaises(SystemExit):
                    mirror.freeze(args)
                source.return_value.close.assert_called_once()
            self.assertEqual(0, json.loads(output.getvalue())["cases"])
            self.assertNotIn(str(path), output.getvalue())

    def test_invalid_identifiers_stop_before_repository_access(self):
        with self.assertRaisesRegex(ValueError, "invalid git id"):
            mirror.immutable(None, {"head": "../opaque-canary", "base": "0"*40})


if __name__ == "__main__":
    unittest.main()
