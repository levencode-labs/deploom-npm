"""Controls for the qualification-only staging gates."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import stage


class StagingTests(unittest.TestCase):
    def test_workflow_token_applies_only_to_the_two_metadata_requests_and_never_to_redirects(self):
        from urllib.request import HTTPRedirectHandler

        observed = []
        def receive(request, **kwargs):
            observed.append(request)
            reply = io.BytesIO(b"{}")
            reply.geturl = lambda: request.full_url
            return reply

        with patch.dict("os.environ", {"GH_TOKEN": "test-only"}), patch.object(stage, "urlopen", side_effect=receive):
            for url in (f"{stage.MCP_API}/actions/runs/{stage.MCP_RUN}",
                        f"{stage.MCP_API}/actions/artifacts/{stage.MCP_ARTIFACT}",
                        stage.NPM_URL, stage.MCP_API + "/unrelated"):
                stage.public_document(url)
        self.assertEqual([r.get_header("Authorization") for r in observed],
                         ["Bearer test-only", "Bearer test-only", None, None])
        redirected = HTTPRedirectHandler().redirect_request(
            observed[0], None, 302, "Found", {}, "https://example.invalid/redirect")
        self.assertIsNone(redirected.get_header("Authorization"))

    def test_registry_requires_exact_404_and_existing_previous_dist(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "registry.json"
            expected = stage.NPM_URL + "/0.2.32"
            published = {"name": "@levencode/deploom", "version": "0.2.31", "dist": {"integrity": "sha512-" + "A" * 86 + "=="}}
            absent = HTTPError(expected, 404, "Not Found", None, io.BytesIO(b'{"error":"version not found"}'))
            with patch.object(stage, "public_document", side_effect=[absent, {"dist-tags": {"latest": "0.2.31"}}, published]):
                stage.registry(dest)
            self.assertEqual(json.loads(dest.read_bytes())["candidateHttpStatus"], 404)

    def test_existing_candidate_and_proxy_refusal_cannot_create_vacancy_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "registry.json"
            error = HTTPError(stage.NPM_URL + "/0.2.32", 403, "Forbidden", None, io.BytesIO(b""))
            with patch.object(stage, "public_document", side_effect=error), self.assertRaises(HTTPError):
                stage.registry(dest)
            with patch.object(stage, "public_document", return_value={"version": "0.2.32"}), self.assertRaisesRegex(ValueError, "occupied"):
                stage.registry(dest)
            self.assertFalse(dest.exists())

    def test_isolated_knowledge_entry_can_run_without_host_staging_imports(self):
        script = Path(__file__).with_name('installed.py')
        program = '''import asyncio, runpy, sys
script = sys.argv[1]
sys.argv[:] = [script, 'knowledge', 'synthetic-launcher']
def enter_probe(coroutine):
    coroutine.close()
    return {'probeEntered': True}
asyncio.run = enter_probe
runpy.run_path(script, run_name='__main__')
'''
        result = subprocess.run([sys.executable, '-I', '-B', '-c', program, str(script)],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {'probeEntered': True})

    def test_unbound_zip_and_wheel_cannot_create_staging_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp)
            payload, wheel = parent / "source.zip", parent / stage.WHEEL_NAME
            for path in (payload, wheel):
                path.write_bytes(b"unexpected bytes")
            destination = parent / "output"
            with self.assertRaisesRegex(ValueError, "archive SHA-256"):
                stage.extract(payload, destination)
            with self.assertRaisesRegex(ValueError, "wheel name or digest"):
                stage.stage(wheel, parent / "registry.json", destination)
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
