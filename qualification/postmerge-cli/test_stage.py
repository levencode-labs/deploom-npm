"""Controls for the qualification-only staging gates."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from urllib.error import HTTPError

import stage


class StagingTests(unittest.TestCase):
    def test_artifact_must_be_the_successful_main_push_ci_on_exact_source(self):
        run = {"id": stage.MCP_RUN, "head_sha": stage.MCP_HEAD, "head_branch": "main", "conclusion": "success",
               "status": "completed", "event": "push", "path": ".github/workflows/ci.yml"}
        artifact = {"id": stage.MCP_ARTIFACT, "name": "installed-candidate-distributions", "expired": False,
                    "digest": "sha256:" + stage.ARCHIVE_SHA,
                    "workflow_run": {"id": stage.MCP_RUN, "head_sha": stage.MCP_HEAD}}
        with patch.object(stage, "public_document", side_effect=[run, artifact]):
            stage.verify_artifact_metadata()
        for field, value in (("status", "in_progress"), ("event", "pull_request"),
                             ("path", ".github/workflows/other.yml"), ("head_sha", "0" * 40)):
            with self.subTest(field=field), patch.object(stage, "public_document", side_effect=[{**run, field: value}, artifact]):
                with self.assertRaisesRegex(ValueError, "accepted public postmerge"):
                    stage.verify_artifact_metadata()

    def test_published_qualification_requires_matching_delivery_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "ci").mkdir()
            (root / "bin").mkdir()
            windows, posix = root / "ci/mcp-release.json", root / "bin/posix-requirements.txt"
            lock = {"repository": "levencode-labs/deploom-mcp", "version": stage.MCP_VERSION,
                    "tag": "v" + stage.MCP_VERSION, "commit": stage.MCP_HEAD, "coreRevision": stage.CORE_HEAD,
                    "url": stage.RELEASE_URL, "sha256": stage.RELEASE_WHEEL_SHA}
            line = f"deploom-mcp @ {stage.RELEASE_URL} --hash=sha256:{stage.RELEASE_WHEEL_SHA}\n"
            windows.write_text(json.dumps(lock))
            posix.write_text(line)
            package = root / "package.json"
            package.write_text(json.dumps({"name": "@levencode/deploom", "version": stage.NPM_VERSION}))
            stage.verify_published_inputs(root)
            for changed in (line * 2, line.replace(stage.RELEASE_WHEEL_SHA, stage.WHEEL_SHA),
                            line.replace(stage.RELEASE_URL, "file:///candidate.whl")):
                posix.write_text(changed)
                with self.assertRaisesRegex(ValueError, "POSIX MCP lock"):
                    stage.verify_published_inputs(root)
            posix.write_text(line)
            windows.write_text(json.dumps({**lock, "sha256": stage.WHEEL_SHA}))
            with self.assertRaisesRegex(ValueError, "Windows MCP lock"):
                stage.verify_published_inputs(root)
            windows.write_text(json.dumps(lock))
            package.write_text(json.dumps({"name": "@levencode/deploom", "version": stage.PREVIOUS}))
            with self.assertRaisesRegex(ValueError, "source npm identity"):
                stage.verify_published_inputs(root)

    def test_actions_wheel_cannot_satisfy_published_gate_or_vice_versa(self):
        for published, other in ((True, stage.WHEEL_SHA), (False, stage.RELEASE_WHEEL_SHA)):
            with self.subTest(published=published), patch.object(stage, "charge", return_value=other):
                with self.assertRaisesRegex(ValueError, "wheel name or digest"):
                    stage.verify_wheel(Path(stage.WHEEL_NAME), published=published)

    def test_installed_payload_is_compared_to_archive_even_if_record_is_rewritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wheel = root / "fixture.whl"
            name = "deploom_mcp/__init__.py"
            record = f"deploom_mcp-{stage.MCP_VERSION}.dist-info/RECORD"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr(name, b"accepted payload")
                archive.writestr(record, b"original record")
            installed = root / "site-packages"
            (installed / name).parent.mkdir(parents=True)
            (installed / record).parent.mkdir(parents=True)
            (installed / name).write_bytes(b"accepted payload")
            (installed / record).write_bytes(b"pip regenerated record")
            self.assertEqual(stage.verify_installed_payload(wheel, installed), 1)
            (installed / name).write_bytes(b"changed payload")
            (installed / record).write_bytes(b"changed record agrees with changed payload")
            with self.assertRaisesRegex(ValueError, "installed payload differs"):
                stage.verify_installed_payload(wheel, installed)

    def test_installed_payload_rejects_traversal_and_empty_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for entry in ("../escape", "deploom_mcp/../../escape", "deploom_mcp\\escape", None):
                with self.subTest(entry=entry):
                    wheel = root / "fixture.whl"
                    with zipfile.ZipFile(wheel, "w") as archive:
                        if entry:
                            archive.writestr(entry, b"bad")
                    with self.assertRaisesRegex(ValueError, "member path|empty"):
                        stage.verify_installed_payload(wheel, root)

    def test_extra_native_module_cannot_shadow_a_verified_python_module(self):
        import importlib.machinery
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wheel = root / "fixture.whl"
            package = root / "site-packages/deploom_mcp"
            package.mkdir(parents=True)
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("deploom_mcp/distribution.py", b"verified python module")
            (package / "distribution.py").write_bytes(b"verified python module")
            self.assertEqual(stage.verify_installed_payload(wheel, package.parent), 1)
            shadow = package / ("distribution" + importlib.machinery.EXTENSION_SUFFIXES[0])
            shadow.write_bytes(b"not executed: native import precedence control")
            found = importlib.machinery.PathFinder.find_spec("distribution", [str(package)])
            self.assertEqual(found.origin, str(shadow))
            with self.assertRaisesRegex(ValueError, "unlisted entry"):
                stage.verify_installed_payload(wheel, package.parent)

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
sys.argv[:] = [script, sys.argv[2], 'synthetic-launcher']
def enter_probe(coroutine):
    coroutine.close()
    return {'probeEntered': True}
asyncio.run = enter_probe
runpy.run_path(script, run_name='__main__')
'''
        for mode in ("knowledge", "private"):
            with self.subTest(mode=mode):
                result = subprocess.run([sys.executable, '-I', '-B', '-c', program, str(script), mode],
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
