"""Offline tests for the checks added to the release handoff."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import read_npm as reader


class PublicReadbackTests(unittest.TestCase):
    def setUp(self):
        self.report = dict(version="0.2.32", tag="npm-v0.2.32", commit="a" * 40)
        tag = "refs/tags/npm-v0.2.32"
        self.subjects = {"upstream.json": {"sha256": "b" * 64}}
        self.definition = {
            "externalParameters": {"workflow": {"ref": tag, "repository": reader.REPO_URL,
                                                 "path": reader.WORKFLOW}},
            "resolvedDependencies": [{"uri": f"git+{reader.REPO_URL}@{tag}", "digest": {"gitCommit": "a" * 40}}],
        }
        self.statement = {
            "_type": "https://in-toto.io/Statement/v1", "predicateType": reader.SLSA,
            "subject": [{"name": "upstream.json", "digest": {"sha256": "b" * 64}}],
            "predicate": {"buildDefinition": self.definition, "runDetails": {
                "metadata": {"invocationId": f"{reader.REPO_URL}/actions/runs/123/attempts/1"}}},
        }

    def bundle(self):
        raw = base64.b64encode(json.dumps(self.statement).encode()).decode()
        return {"bundle": {"dsseEnvelope": {"payload": raw}}}

    def test_subjects_and_invocation_must_be_unambiguous(self):
        def check(*rows):
            return reader.provenance({"attestations": rows}, self.report, self.subjects)

        self.assertEqual(check(self.bundle())[1], 123)
        with self.assertRaisesRegex(reader.Mismatch, "UNIQUE_SLSA_BUNDLE"):
            check(self.bundle(), self.bundle())
        self.statement["subject"] *= 2
        with self.assertRaisesRegex(reader.Mismatch, "SIGNED_SUBJECTS"):
            check(self.bundle())
        self.statement["subject"].pop()
        self.statement["subject"][0]["digest"]["sha256"] = "c" * 64
        with self.assertRaisesRegex(reader.Mismatch, "SIGNED_SUBJECTS"):
            check(self.bundle())

    def test_signed_source_ref_workflow_and_commit_are_all_required(self):
        for fields, changed in [
            (self.definition["externalParameters"]["workflow"], {"path": ".github/workflows/ci.yml"}),
            (self.definition["externalParameters"]["workflow"], {"ref": "refs/heads/main"}),
            (self.definition["resolvedDependencies"][0]["digest"], {"gitCommit": "c" * 40}),
        ]:
            with self.subTest(changed=changed), patch.dict(fields, changed):
                with self.assertRaisesRegex(reader.Mismatch, "SIGNED_SOURCE"):
                    reader.provenance({"attestations": [self.bundle()]}, self.report, self.subjects)

    def test_strict_gh_verification_requests_exact_source_and_signer(self):
        gh = Mock()
        reader.verify_bundle(gh, Path("registry.tgz"), "sha512", Path("npm.json"), Path("root.jsonl"),
                             self.report["tag"], commit=self.report["commit"])
        args = gh.call_args.args
        for option, expected in [
            ("--source-ref", "refs/tags/npm-v0.2.32"), ("--source-digest", self.report["commit"]),
            ("--signer-digest", self.report["commit"]), ("--signer-workflow", reader.REPO + "/" + reader.WORKFLOW),
            ("--repo", reader.REPO), ("--digest-alg", "sha512"),
        ]:
            self.assertEqual(args[args.index(option) + 1], expected)
        self.assertIn("--deny-self-hosted-runners", args)

    def test_historical_handoff_preserves_original_gh_arguments_and_single_package(self):
        gh = Mock()
        reader.verify_bundle(gh, Path("archive.tgz"), "sha256", Path("bundle.jsonl"), Path("root.jsonl"),
                             "npm-v0.2.21-next.4")
        gh.assert_called_once_with("attestation", "verify", "archive.tgz", "--repo", reader.REPO,
                                   "--digest-alg", "sha256", "--bundle", "bundle.jsonl",
                                   "--custom-trusted-root", "root.jsonl",
                                   "--signer-workflow", reader.REPO + "/" + reader.WORKFLOW,
                                   "--source-ref", "refs/tags/npm-v0.2.21-next.4")
        archived = dict(schema=1, repository=reader.REPO, name=reader.PACKAGE, version="0.2.21-next.4",
                        tarball="levencode-deploom-0.2.21-next.4.tgz")
        assets = {archived["tarball"]: {}, "upstream.json": {}}
        self.assertEqual(reader.archive_entries(archived, archived["version"], assets),
                         [(archived["tarball"], archived)])

    @patch.object(reader, "get")
    def test_dist_tag_or_provenance_redirect_cannot_replace_exact_publication(self, get):
        integrity = "sha512-" + base64.b64encode(bytes(64)).decode()
        dist = {"integrity": integrity, "tarball": "https://registry.npmjs.org/@levencode/deploom/-/deploom-0.2.32.tgz",
                "attestations": {"url": "https://registry.npmjs.org/-/npm/v1/attestations/@levencode%2fdeploom@0.2.32",
                                 "provenance": {"predicateType": reader.SLSA}}}
        record = dict(name=reader.PACKAGE, version="0.2.32", dist=dist)
        catalog = {"name": reader.PACKAGE, "versions": {"0.2.32": record}, "dist-tags": {"latest": "0.2.31"}}
        with self.assertRaisesRegex(reader.Mismatch, "LATEST_TAG"):
            reader.registry(self.report, record, catalog)
        catalog["dist-tags"]["latest"] = "0.2.32"
        dist["attestations"]["url"] = "https://invalid.example/provenance"
        with self.assertRaisesRegex(reader.Mismatch, "REGISTRY_PROVENANCE_URL"):
            reader.registry(self.report, record, catalog)
        get.assert_not_called()

    @patch.object(reader, "api")
    def test_wrong_annotated_target_and_off_main_tag_rejected(self, api):
        tag = self.report["tag"]
        ref = {"ref": "refs/tags/" + tag, "object": {"sha": "b" * 40, "type": "tag"}}
        obj = {"tag": tag, "sha": "b" * 40, "object": {"type": "commit", "sha": "c" * 40}}
        api.return_value = obj
        with self.assertRaisesRegex(reader.Mismatch, "TAG_TARGET"):
            reader.source(self.report, ref)
        obj["object"]["sha"] = self.report["commit"]
        api.side_effect = [obj, {"ref": "refs/heads/main", "object": {"sha": "d" * 40, "type": "commit"}},
                           {"status": "diverged"}]
        with self.assertRaisesRegex(reader.Mismatch, "RELEASE_NOT_ON_MAIN"):
            reader.source(self.report, ref)

    @patch.object(reader, "get")
    def test_second_wave_requires_latest_while_first_wave_is_retained(self, get):
        dist = dict(integrity="sha512-" + base64.b64encode(bytes(64)).decode(),
                    tarball="https://registry.npmjs.org/@levencode/deploom/-/deploom-0.2.33.tgz",
                    attestations={"url": "https://registry.npmjs.org/-/npm/v1/attestations/@levencode%2fdeploom@0.2.33",
                                  "provenance": {"predicateType": reader.SLSA}})
        record = dict(name=reader.PACKAGE, version="0.2.33", dist=dist)
        catalog = {"name": reader.PACKAGE, "versions": {"0.2.33": record}, "dist-tags": {"latest": "0.2.32"}}
        with self.assertRaisesRegex(reader.Mismatch, "LATEST_TAG"):
            reader.registry({"version": "0.2.33"}, record, catalog)
        get.assert_not_called()

    @patch.object(reader, "check")
    def test_second_wave_needs_the_exact_public_component(self, check):
        with tempfile.TemporaryDirectory() as temp:
            wheel = Path(temp) / "fixture.whl"
            wheel.write_bytes(b"example")
            lock = dict(commit="b" * 40, version="0.2.36", coreRevision="c" * 40)
            check.return_value = dict(status="BLOCKED")
            with self.assertRaises(reader.Blocked):
                reader.verify_second_wave(lock, wheel)
            check.return_value = dict(**lock, status="PASS", hostImmutable=True, run="test",
                                      assets={wheel.name: {"digest": "sha256:" + reader.stage.charge(wheel)}})
            self.assertEqual(reader.verify_second_wave(lock, wheel), "test")
            with self.assertRaises(reader.Mismatch):
                reader.verify_second_wave(dict(lock, coreRevision="d" * 40), wheel)
            wheel.write_bytes(b"changed")
            with self.assertRaises(reader.Mismatch):
                reader.verify_second_wave(lock, wheel)
            check.assert_called_with("mcp", "wave2")

    def test_changed_registry_archive_rejected_even_with_the_right_size(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "package.tgz"
            path.write_bytes(b"test")
            entry = {"integrity": "sha512-" + base64.b64encode(hashlib.sha512(b"test").digest()).decode(),
                     "bytes": 4}
            reader.verify_integrity(path, entry)
            path.write_bytes(b"fake")
            with self.assertRaisesRegex(ValueError, "Archive differs"):
                reader.verify_integrity(path, entry)

    @patch.object(reader, "api")
    @patch.object(reader, "get")
    def test_unavailable_endpoints_do_not_count_as_publication(self, get, api):
        get.side_effect = [b'{"dist-tags":{"latest":"0.2.31"}}', reader.Blocked("REGISTRY_HTTP_404")]
        api.side_effect = [reader.Blocked("TAG_REF_HTTP_404"), reader.Blocked("RELEASE_HTTP_404")]
        with self.assertRaisesRegex(reader.Blocked, "REGISTRY_HTTP_404,TAG_REF_HTTP_404,RELEASE_HTTP_404"):
            reader.read(self.report, None)
        self.assertNotIn("provenanceVerified", self.report)


if __name__ == "__main__":
    unittest.main()
