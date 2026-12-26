"""Offline checks for the public candidate artifact and its fetch boundary."""

import base64
import contextlib
import hashlib
import http.client
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("fetch_candidates", Path(__file__).with_name("fetch_candidates.py"))
fetch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch)

EXPECTED_PACKAGES = {"react", "react-dom", "vite", "eslint", "typescript", "webpack", "stylelint"}
REGISTRY = "https://registry.npmjs.org"
BEFORE = b"before bytes"
AFTER = b"after bytes"


def release(name, version, raw):
    return {
        "name": name, "version": version,
        "dist": {
            "tarball": f"{REGISTRY}/{name}/-/{name}-{version}.tgz",
            "integrity": "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode("ascii"),
        },
    }


def packument(name):
    return {
        "name": name,
        "dist-tags": {"latest": "19.0.0"},
        "versions": {
            "18.10.0": release(name, "18.10.0", BEFORE),
            "18.2.0": {},
            "18.99.0-rc.1": {},
            "18.010.99": {},
            "19.0.0": release(name, "19.0.0", AFTER),
            "19.1.0": {},
        },
        "time": {"18.10.0": "2026-02-01", "19.0.0": "2026-01-01"},
    }


class CandidateArtifactTests(unittest.TestCase):
    def test_partial_run_preserves_bytes_and_reports_every_package(self):
        react_raw = (json.dumps(packument("react"), indent=4) + "\n\n").encode()
        redirect_data = packument("react-dom")
        redirect_data["versions"]["18.10.0"]["dist"]["tarball"] += "?next=untrusted"
        bad_sri = packument("webpack")
        bad_sri["versions"]["18.10.0"]["dist"]["integrity"] = "sha1-x"
        missing = packument("stylelint")
        del missing["versions"]["18.10.0"], missing["versions"]["18.2.0"]

        responses = {
            "/react": react_raw,
            "/react/-/react-18.10.0.tgz": BEFORE,
            "/react/-/react-19.0.0.tgz": AFTER,
            "/react-dom": json.dumps(redirect_data).encode(),
            "/vite": fetch.FetchError("HTTP_503"),
            "/eslint": fetch.FetchError("HTTP_429"),
            "/typescript": json.dumps(packument("typescript")).encode(),
            "/typescript/-/typescript-18.10.0.tgz": BEFORE,
            "/typescript/-/typescript-19.0.0.tgz": b"changed",
            "/webpack": json.dumps(bad_sri).encode(),
            "/stylelint": json.dumps(missing).encode(),
        }
        requests = []

        def fake_read(path, limit, accept):
            requests.append((path, limit, accept))
            result = responses[path]
            if isinstance(result, Exception):
                raise result
            return result

        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp, "candidates")
            stdout = io.StringIO()
            with patch.object(fetch, "read_registry", fake_read), patch.object(fetch.sys, "argv", ["fetch", str(out)]), \
                    patch.object(fetch.time, "time", return_value=1700000000.75), contextlib.redirect_stdout(stdout):
                self.assertEqual(fetch.main(), 0)
            self.assertEqual(stdout.getvalue(), "Packages fetched: 1/7\n")
            index = json.loads((out / "index.json").read_bytes())
            self.assertEqual(index, {
                "schema": 1, "fetchedAt": 1700000000, "packages": {
                    "react": {"from": "18.10.0", "to": "19.0.0"},
                    "react-dom": {"error": "TARBALL_URL"},
                    "vite": {"error": "HTTP_503"},
                    "eslint": {"error": "HTTP_429"},
                    "typescript": {"error": "SRI_MISMATCH"},
                    "webpack": {"error": "INVALID_SRI"},
                    "stylelint": {"error": "NO_PREVIOUS_MAJOR"},
                },
            })
            self.assertEqual({entry.name for entry in out.iterdir()}, {"index.json", "react"})
            self.assertEqual({entry.name for entry in (out / "react").iterdir()},
                             {"packument.json", "before.tgz", "after.tgz"})
            self.assertEqual((out / "react/packument.json").read_bytes(), react_raw)
            self.assertEqual((out / "react/before.tgz").read_bytes(), BEFORE)
            self.assertEqual((out / "react/after.tgz").read_bytes(), AFTER)

        self.assertEqual(set(responses), {path for path, _, _ in requests})
        self.assertEqual(len(requests), len(responses))
        for path, limit, accept in requests:
            if path[1:] in EXPECTED_PACKAGES:
                self.assertEqual((limit, accept), (32_000_000, "application/json"))
            else:
                self.assertEqual((limit, accept), (16_000_000, "application/octet-stream"))

    def test_unstable_latest_and_ambiguous_packument_are_rejected(self):
        data = packument("vite")
        data["dist-tags"]["latest"] = "19.0.0-rc.1"
        for raw, code in (
            (json.dumps(data).encode(), "INVALID_LATEST"),
            (b'{"name":"vite","name":"vite"}', "INVALID_PACKUMENT"),
        ):
            with self.subTest(code=code), self.assertRaisesRegex(fetch.FetchError, f"^{code}$"):
                fetch.read_packument("vite", lambda *_: raw)

    def test_existing_output_and_failed_index_readback_are_fatal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            existing = root / "index.json"
            existing.write_bytes(b"keep")
            with patch.object(fetch, "read_registry") as read, \
                    patch.object(fetch.sys, "argv", ["fetch", str(root)]), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fetch.main(), 1)
            read.assert_not_called()
            self.assertEqual(existing.read_bytes(), b"keep")

            output = root / "new"
            with patch.object(fetch, "read_registry", side_effect=fetch.FetchError("HTTP_503")), \
                    patch.object(fetch.sys, "argv", ["fetch", str(output)]), \
                    patch.object(Path, "read_bytes", side_effect=OSError), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fetch.main(), 1)
            self.assertFalse((output / "index.json").exists())


class RegistryBoundaryTests(unittest.TestCase):
    def test_bounded_get_and_safe_failures(self):
        for response, body, code in (
            (b"200 OK\r\nContent-Length: 3\r\n\r\nabc", b"abc", None),
            (b"200 OK\r\nContent-Length: 4\r\n\r\nabcd", None, "SIZE_LIMIT"),
            (b"200 OK\r\n\r\nabcd", None, "SIZE_LIMIT"),
            (b"200 OK\r\nContent-Length: 3\r\n\r\nab", None, "INCOMPLETE_RESPONSE"),
            (b"302 Found\r\nLocation: https://untrusted.invalid/\r\n\r\n", None, "HTTP_302"),
            (b"429 Too Many Requests\r\n\r\nprivate", None, "HTTP_429"),
            (b"503 Unavailable\r\n\r\nprivate", None, "HTTP_503"),
        ):
            with self.subTest(code=code), patch.object(fetch.http.client, "HTTPSConnection") as factory:
                connection = factory.return_value
                wire = io.BytesIO(b"HTTP/1.1 " + response)
                with patch.object(connection.sock, "makefile", return_value=wire):
                    message = http.client.HTTPResponse(connection.sock)
                    message.begin()
                    connection.getresponse.return_value = message
                    if code:
                        with self.assertRaisesRegex(fetch.FetchError, f"^{code}$"):
                            fetch.read_registry("/react", 3, "application/json")
                    else:
                        self.assertEqual(fetch.read_registry("/react", 3, "application/json"), body)

                factory.assert_called_once_with("registry.npmjs.org", timeout=15)
                connection.request.assert_called_once_with(
                    "GET", "/react", headers={"Accept": "application/json", "Accept-Encoding": "identity"},
                )
                connection.close.assert_called_once()

    def test_timeout_is_redacted(self):
        with patch.object(fetch.http.client, "HTTPSConnection") as factory:
            factory.return_value.request.side_effect = TimeoutError("private")
            with self.assertRaisesRegex(fetch.FetchError, "^TIMEOUT$"):
                fetch.read_registry("/react", 3, "application/json")
            factory.return_value.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
