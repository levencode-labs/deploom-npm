"""Coverage counts must remain reproducible, source-bound and conservatively scoped."""
import copy
from contextlib import chdir, closing
import hashlib
import json
import os
import socket
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import coverage_map
from coverage_identity import recommendation_id
from evidence_scopes import canonical
from deploom_mcp import shared_records_v2, shared_records_v3

ROOT = Path(__file__).resolve().parents[1]
RAW = json.loads((ROOT / "knowledge/v2/records.json").read_bytes())["records"]
B_ROWS = [row for row in RAW if row["id"].startswith("stageb-")]
NINE_ROWS = [row for row in RAW if row["id"].startswith("precodex-")]


def scoped(row):
    row = copy.deepcopy(row)
    row["evidenceScope"] = {"schema": 1, "level": "fixture-behavior", "retainedInputSha256": "a" * 64,
                            "archiveStatus": "UNKNOWN", "archiveReason": "MISSING_ARCHIVE_EVIDENCE",
                            "projectStatus": "UNKNOWN", "conditionsRequired": True}
    return row


class CoverageIdentityTests(unittest.TestCase):
    def test_provenance_duplicates_group_and_keep_counts(self):
        row = scoped(B_ROWS[0])
        other = copy.deepcopy(row)
        other.update(id="another-reviewed-source", title="Another title", summary="Another summary")
        other["evidence"]["fixtureSha256"] = "b" * 64
        other["evidenceScope"]["level"] = "typecheck"
        self.assertEqual(recommendation_id(row), recommendation_id(other))
        actual = coverage_map.metrics([row, other])
        self.assertEqual((2, 1, 1), (actual["records"], actual["distinctRecommendations"], actual["mergedRecords"]))
        self.assertEqual(1, actual["evidenceLevels"]["typecheck"]["records"])
        self.assertEqual(1, actual["evidenceLevels"]["fixture-behavior"]["records"])

    def test_different_actions_conditions_cohorts_managers_and_transitions_do_not_merge(self):
        row = B_ROWS[0]
        mutations = [
            ("actions", ["Use another repair"]), ("conditions", ["Use the incompatible cohort"]),
            ("verification", ["Check another application result"]), ("packageManagers", ["pnpm"]),
            ("verifiedTransitions", [{"from": "1.0.0", "to": "2.0.0"}]), ("kind", "incompatibility"),
        ]
        for key, value in mutations:
            if row[key] == value:
                continue
            changed = copy.deepcopy(row)
            changed[key] = value
            self.assertNotEqual(recommendation_id(row), recommendation_id(changed), key)

    def test_order_independent_sets_but_ordered_actions_and_verification(self):
        row = copy.deepcopy(B_ROWS[0])
        reordered = copy.deepcopy(row)
        reordered["conditions"].reverse()
        reordered["packageManagers"].reverse()
        reordered["verifiedTransitions"].reverse()
        self.assertEqual(recommendation_id(row), recommendation_id(reordered))
        for key in ("actions", "verification"):
            reordered = copy.deepcopy(row)
            reordered[key].reverse()
            self.assertNotEqual(recommendation_id(row), recommendation_id(reordered))

    def test_real_b_coupled_repairs_stay_distinct(self):
        rows = [row for row in B_ROWS if row["id"].startswith("stageb-react-")]
        self.assertEqual(2, len(rows))
        self.assertEqual(2, len({recommendation_id(row) for row in rows}))
        self.assertEqual(2, coverage_map.metrics(rows)["distinctRecommendations"])

    def test_shared_identity_vectors(self):
        fixture = json.loads((ROOT / "knowledge/review/recommendation-identity-v1.json").read_bytes())
        by_id = {row["id"]: row for row in RAW}
        for item in fixture["vectors"]:
            self.assertEqual(item["recommendationId"], recommendation_id(by_id[item["recordId"]]))
        canonicalization = json.loads((ROOT / "knowledge/review/recommendation-identity-canonicalization-v1.json").read_bytes())
        for item in canonicalization["vectors"]:
            self.assertEqual(item["recommendationId"], recommendation_id(item["record"]), item["name"])


class ReceivingCollectorPortabilityTests(unittest.TestCase):
    def test_pinned_collector_replay_writes_utf8_lf_and_posix_path_order(self):
        with tempfile.TemporaryDirectory(prefix='portable collector ') as folder:
            root = Path(folder)
            collector = root / 'collect.py'
            original = b'{"value":"\xd0\x9d"}\n'
            (root / 'receipt.json').write_bytes(original)
            collector.write_text(
                "def collect(source, target):\n"
                "    target.mkdir()\n"
                "    text = (source / 'receipt.json').read_text()\n"
                "    (target / 'summary.json').write_text(text, encoding='utf-8', newline='\\r\\n')\n"
                "    files = '{\"schema\":1,\"files\":[{\"path\":\"a/s.txt\",\"bytes\":4},"
                "{\"path\":\"Z/log.txt\",\"bytes\":8}]}'\n"
                "    (target / 'manifest.json').write_text(files + '\\n', encoding='utf-8', newline='\\r\\n')\n",
                encoding='utf-8',
            )
            target = root / 'result'
            result = coverage_map.receiving_wave_receipts.collect_portably(collector, root, target)
            self.assertEqual({'value': '\u041d'}, result)
            self.assertEqual(original, (root / 'receipt.json').read_bytes())
            self.assertEqual(original, (target / 'summary.json').read_bytes())
            manifest = (target / 'manifest.json').read_bytes()
            self.assertNotIn(b'\r', manifest)
            self.assertEqual([{'path': 'Z/log.txt', 'bytes': 8}, {'path': 'a/s.txt', 'bytes': 4}],
                             json.loads(manifest)['files'])


class CoverageInputBudgetTests(unittest.TestCase):
    def test_reads_and_hashes_public_inputs_above_the_generic_limit(self):
        row = RAW[0]
        entries = json.loads((ROOT / "knowledge/v3/evidence-scopes.json").read_bytes())["sources"]
        entry = next(item for item in entries if item["source"] == row["evidence"]["source"])
        decision = next(item for item in entry["records"] if item["id"] == row["id"])
        git_dir = subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], cwd=ROOT, text=True).strip()
        trusted = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        sources = {
            "knowledge/v2/records.json": canonical({"schema": 2, "records": [row]}) + b" " * 8_000_000,
            "knowledge/v3/evidence-scopes.json": canonical({"schema": 1, "sources": [dict(entry, records=[decision])]})
            + b" " * 8_000_000,
            "knowledge/coverage-inputs.json": canonical({"schema": 1, "trustedCommit": trusted,
                                                          "qualificationBundles": []}),
        }
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            for name in ("cache/coverage_map.py", "cache/coverage_identity.py", "cache/evidence_scopes.py",
                         "ci/stage_b_receipts.py", "ci/precodex_knowledge_receipts.py", "ci/receiving_wave_receipts.py",
                         ".github/actions/setup-cache-consumer/action.yml", "ci/cache-requirements.txt"):
                path = repo / name
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, path)
            for name, raw in sources.items():
                path = repo / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            (repo / ".git").write_text(f"gitdir: {git_dir}\n", encoding="utf-8")
            with chdir(repo):
                result = coverage_map.build(repo)
            digests = {item["path"]: item["sha256"] for item in result["provenance"]["inputs"]}
            self.assertEqual({name: hashlib.sha256(raw).hexdigest() for name, raw in sources.items()},
                             {name: digests[name] for name in sources})
            self.assertEqual(1, result["states"]["prepared"]["metrics"]["records"])


class CoverageGenerationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(socket, "create_connection", side_effect=AssertionError("Network is forbidden")):
            cls.first = coverage_map.build()
            cls.second = coverage_map.build()

    def test_repeated_full_generation_is_byte_identical(self):
        self.assertEqual(canonical(self.first), canonical(self.second))
        self.assertEqual(coverage_map.markdown(self.first), coverage_map.markdown(self.second))
        self.assertEqual(coverage_map.markdown(self.first, russian=True), coverage_map.markdown(self.second, russian=True))

    def test_retains_all_corpus_and_explicit_review_counts(self):
        prepared = self.first["states"]["prepared"]
        self.assertEqual(1776, prepared["metrics"]["records"])
        self.assertEqual(700, prepared["metrics"]["packages"])
        self.assertEqual(1730, prepared["metrics"]["exactTransitions"])
        self.assertEqual(261, prepared["metrics"]["evidenceLevels"]["fixture-behavior"]["records"])
        self.assertEqual(117, self.first["provenance"]["reviewedSources"])
        self.assertEqual(1496, self.first["provenance"]["retainedInputEntries"])
        self.assertEqual({"npm": 1714, "pnpm": 186, "yarn": 198},
                         {name: counts["records"] for name, counts in prepared["metrics"]["packageManagers"].items()})
        self.assertIsNone(prepared["revision"])
        self.assertEqual("NOT_SIGNED", prepared["signature"])
        for state in ("published", "local"):
            self.assertEqual("NOT_OBSERVED", self.first["states"][state]["status"])
            self.assertIsNone(self.first["states"][state]["metrics"])

    def test_platform_browser_claims_require_retained_execution_evidence(self):
        prepared = self.first["states"]["prepared"]
        expected = {row["id"] for row in B_ROWS}
        new = {row["id"] for row in NINE_ROWS}
        self.assertEqual(9, len(new))
        wave = {row["id"] for row in RAW if row["id"].startswith("receiving-20261210-")}
        cross = {identity for identity in wave if "-e01-" in identity or "-r01-" in identity}
        self.assertEqual((len(wave), len(cross)), (10, 2))
        self.assertEqual(expected | new | wave, set(prepared["platforms"]["Linux"]["recordIds"]))
        self.assertEqual(24, prepared["platforms"]["Linux"]["distinctRecommendations"])
        for platform in ("Windows", "macOS"):
            self.assertEqual(expected | cross, set(prepared["platforms"][platform]["recordIds"]))
            self.assertEqual(7, prepared["platforms"][platform]["distinctRecommendations"])
        browser_rows = {row["id"] for row in B_ROWS if row["id"].startswith("stageb-react-")}
        new_browser_rows = {"precodex-angular22-create-ng-module-consumer", "precodex-typescript7-runtime-alias-consumers",
                            "precodex-vite-react6-explicit-babel-transform", "precodex-vue3-create-app-consumer",
                            "precodex-webpack5-browser-path-and-asset"}
        self.assertEqual(browser_rows | new_browser_rows | {r for r in wave if "-v0" in r}, set(prepared["browsers"]["Chromium"]["recordIds"]))
        for browser in ("Firefox", "WebKit"):
            self.assertEqual(browser_rows | {r for r in wave if "-v01-" in r}, set(prepared["browsers"][browser]["recordIds"]))
        self.assertEqual(1752, prepared["recordsWithoutPlatformEvidence"])
        self.assertEqual(1767, prepared["recordsWithoutBrowserEvidence"])
        matrices = {item["matrix"]: item for item in self.first["qualificationEvidence"]}
        self.assertEqual({"historical-stageb-10": 10, "precodex-20": 20, "precodex-knowledge-9": 9, "receiving-projects-20261210": 24},
                         {name: item["verifiedLegs"] for name, item in matrices.items()})
        self.assertTrue(all(not item["recordIds"] for item in matrices["historical-stageb-10"]["observations"]))
        for evidence in matrices.values():
            for observation in evidence["observations"]:
                self.assertNotIn("\\", observation["report"])
                self.assertTrue((ROOT / observation["report"]).is_file())
                if "browser" in observation:
                    self.assertFalse(observation["browser"]["physicalDevice"])
                    if observation["browser"]["name"] in ("Firefox", "WebKit"):
                        self.assertEqual(["desktop"], observation["browser"]["viewports"])

    def test_receiving_wave_keeps_profile_refusals_and_real_behavior_separate(self):
        wave = self.first["states"]["prepared"]["receivingProjectWave"]
        self.assertEqual((wave["nativeCells"], wave["managerContexts"]), (14, 10))
        self.assertEqual(wave["newStrongPackages"], ["@eslint/js"])
        self.assertEqual(wave["leftMetadataOnly"], ["@eslint/js"])
        self.assertEqual(wave["delta"]["typecheck"], 2)
        self.assertEqual(wave["delta"]["fixture-behavior"], 8)
        matrix = next(row for row in self.first["qualificationEvidence"] if row["matrix"] == wave["matrix"])
        profiles = [row for row in matrix["observations"] if row["suite"] == "manager-profile"]
        self.assertEqual(len(profiles), 10)
        self.assertTrue(all(not row["recordIds"] for row in profiles))
        self.assertEqual({row["case"] for row in profiles if row["status"] == "UNSUPPORTED"},
                         {"pnpm-workspace", "pnpm-peer", "yarn-pnp-workspace", "yarn-pnp-peer"})

    def test_receiving_wave_rejects_unrelated_or_promoted_records(self):
        item = next(entry for entry in self.first["qualificationEvidence"] if entry["matrix"] == "receiving-projects-20261210")
        bundle = str(Path(item["input"]["path"]).parent)
        rows = [scoped(row) for row in RAW if row["id"].startswith("receiving-20261210-")]
        self.assertEqual(len(rows), 10)
        # A behavior claim substituted for T01's narrower typecheck is inadmissible.
        with self.assertRaisesRegex(ValueError, "exact source, manager and evidence scope"):
            coverage_map.qualification_coverage(ROOT, bundle, rows)
        with self.assertRaisesRegex(ValueError, "Missing or extra reviewed"):
            coverage_map.qualification_coverage(ROOT, bundle, rows[:-1])

    def test_changed_input_and_missing_output_detect_staleness(self):
        with tempfile.TemporaryDirectory() as tmp:
            outputs = coverage_map.outputs(self.first, Path(tmp))
            for path, data in outputs.items(): path.write_bytes(data)
            coverage_map.check_outputs(outputs)
            changed = copy.deepcopy(self.first)
            changed["provenance"]["inputs"][0]["sha256"] = "f" * 64
            with self.assertRaisesRegex(ValueError, "stale"):
                coverage_map.check_outputs(coverage_map.outputs(changed, Path(tmp)))
            next(iter(outputs)).unlink()
            with self.assertRaisesRegex(ValueError, "stale"):
                coverage_map.check_outputs(outputs)

    def test_corrupted_retained_report_fails_before_platform_claim(self):
        original = coverage_map.bounded
        def altered(path, limit=8_000_000):
            data = original(path, limit)
            return data + b" " if str(path).endswith("execution.json") else data
        with patch.object(coverage_map, "bounded", side_effect=altered), self.assertRaisesRegex(ValueError, "Retained member changed"):
            coverage_map.qualification_coverage(ROOT, "knowledge/review/stage-b/qualification", B_ROWS)


class NativeQualificationBindingTests(unittest.TestCase):
    folder = ROOT / "knowledge/review/pre-codex/knowledge-qualification"

    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((cls.folder / "manifest.json").read_bytes())
        cls.observed = json.loads((cls.folder / "github-observation.json").read_bytes())

    def test_retained_native_jobs_and_source_identity_match(self):
        self.assertEqual(9, len(coverage_map.native_observation(self.folder, self.manifest)))

    def test_native_job_artifact_and_run_relabeling_is_rejected(self):
        mutations = [
            lambda x: x["run"].update(conclusion="failure"),
            lambda x: x["run"].update(head_sha="a" * 40),
            lambda x: x["run"].update(path=".github/workflows/other.yml"),
            lambda x: x["jobs"]["jobs"][0].update(conclusion="failure"),
            lambda x: x["jobs"]["jobs"][0].update(head_sha="b" * 40),
            lambda x: x["jobs"]["jobs"][0].update(labels=["macos-15"]),
            lambda x: x["jobs"]["jobs"][0].update(name="Pre-Codex contract (invented)"),
            lambda x: x["artifacts"]["artifacts"][0].update(digest="sha256:" + "c" * 64),
            lambda x: x["artifacts"]["artifacts"][0]["workflow_run"].update(head_sha="d" * 40),
            lambda x: x["jobs"]["jobs"].append(x["jobs"]["jobs"][0]),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                observed = copy.deepcopy(self.observed); mutate(observed)
                raw = canonical(observed)
                manifest = copy.deepcopy(self.manifest)
                manifest["verification"]["githubObservation"]["sha256"] = hashlib.sha256(raw).hexdigest()
                with patch.object(coverage_map, "bounded", return_value=raw), self.assertRaises(ValueError):
                    coverage_map.native_observation(self.folder, manifest)

    def test_unarchived_execution_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name) / "qualification"
            shutil.copytree(self.folder, folder)
            (folder / "artifacts/invented-execution.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "Unbound retained artifact file"):
                coverage_map.retained_artifacts(folder, self.manifest)

    def test_symlink_cannot_substitute_an_unarchived_report(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name) / "qualification"
            shutil.copytree(self.folder, folder)
            report = next((folder / "artifacts").rglob("execution.json"))
            target = report.with_name("unarchived.json")
            report.rename(target); report.symlink_to(target.name)
            with self.assertRaisesRegex(ValueError, "Non-regular retained"):
                coverage_map.retained_artifacts(folder, self.manifest)

    def test_source_manager_and_exact_tuple_are_required_for_record_binding(self):
        row = B_ROWS[0]
        source, claim = row["evidence"]["source"], row["evidence"]["claim"]
        self.assertEqual([row["id"]], coverage_map.bound_records([row], source, "npm", [claim]))
        self.assertEqual([], coverage_map.bound_records([row], source + "-changed", "npm", [claim]))
        self.assertEqual([], coverage_map.bound_records([row], source, "unverified", [claim]))
        other = dict(claim, to="999.0.0")
        self.assertEqual([], coverage_map.bound_records([row], source, "npm", [other]))

    def test_latest_job_context_cannot_relabel_an_original_receipt_attempt(self):
        bundle = "knowledge/review/pre-codex/stage-b-expanded-qualification"
        folder = ROOT / bundle
        manifest_path = folder / "manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        first = json.loads((folder / "github-jobs-attempt-1.json").read_bytes())["jobs"]
        latest = json.loads((folder / "github-jobs-attempt-2.json").read_bytes())["jobs"]
        leg = next(row for row in manifest["legs"] if row["runAttempt"] == 1)
        original_job = next(row for row in first if row["id"] == leg["jobId"])
        copied_context = next(row for row in latest if row["name"] == original_job["name"])
        leg.update(jobId=copied_context["id"], runAttempt=2)
        original = coverage_map.bounded
        def altered(path, limit=8_000_000):
            return canonical(manifest) if Path(path) == manifest_path else original(path, limit)
        with patch.object(coverage_map, "bounded", side_effect=altered), self.assertRaisesRegex(ValueError, "Native verified leg identity differs"):
            coverage_map.qualification_coverage(ROOT, bundle, B_ROWS)


class SignedStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.key = Ed25519PrivateKey.generate()
        self.pin = self.root / "public.hex"
        self.pin.write_text(self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex())
        pin_patch = patch.object(shared_records_v2, "public_key_file", self.pin)
        pin_patch.start()
        self.addCleanup(pin_patch.stop)
        self.rows = [scoped(row) for row in B_ROWS]
        self.create_edition(2)
        self.create_edition(3)

    def create_edition(self, version, *, revision=42, missing_scope=False):
        folder = self.root / f"v{version}"
        folder.mkdir(exist_ok=True)
        groups = {}
        for record in self.rows:
            row = copy.deepcopy(record)
            if version == 2 or missing_scope: row.pop("evidenceScope", None)
            bucket = hashlib.sha256(row["package"].encode()).hexdigest()[:2]
            groups.setdefault(bucket, []).append(row)
        index = {"schema": version, "revision": revision, "sourceSha256": str(version) * 64,
                 "recordCount": len(self.rows), "buckets": {}}
        for bucket, rows in groups.items():
            raw = canonical({"schema": 2, "records": rows})
            digest = hashlib.sha256(raw).hexdigest()
            name = f"shards/{bucket}/{digest}.json"
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            index["buckets"][bucket] = [{"path": name, "sha256": digest, "bytes": len(raw), "records": len(rows)}]
        raw = canonical(index)
        (folder / "index.json").write_bytes(raw)
        domain = shared_records_v2.DOMAIN if version == 2 else shared_records_v3.DOMAIN
        (folder / "index.sig").write_bytes(self.key.sign(domain + hashlib.sha256(raw).digest()))

    def test_two_verified_representations_count_one_logical_corpus(self):
        result = coverage_map.publication_snapshot(self.root, self.rows)
        self.assertEqual(5, result["metrics"]["records"])
        self.assertEqual({"v2", "v3"}, set(result["editions"]))
        self.assertEqual("v3", result["selectedEdition"])
        self.assertTrue(result["matchesPreparedCorpus"])
        self.assertEqual("NOT_CHECKED", result["liveAvailability"])

    def test_bad_signature_changed_shard_missing_scope_and_mixed_revision_reject(self):
        v3 = self.root / "v3"
        signature = (v3 / "index.sig").read_bytes()
        (v3 / "index.sig").write_bytes(b"x" * 64)
        with self.assertRaises(InvalidSignature): coverage_map.publication_snapshot(self.root, self.rows)
        (v3 / "index.sig").write_bytes(signature)
        shard = next((v3 / "shards").rglob("*.json"))
        raw = shard.read_bytes()
        shard.write_bytes(raw + b" ")
        with self.assertRaises(ValueError): coverage_map.publication_snapshot(self.root, self.rows)
        shard.write_bytes(raw)
        self.create_edition(3, missing_scope=True)
        with self.assertRaisesRegex(ValueError, "scope"): coverage_map.publication_snapshot(self.root, self.rows)
        self.create_edition(3, revision=43)
        with self.assertRaisesRegex(ValueError, "revisions differ"): coverage_map.publication_snapshot(self.root, self.rows)

    def test_legacy_only_does_not_invent_scopes(self):
        (self.root / "v3/index.json").unlink()
        result = coverage_map.publication_snapshot(self.root, self.rows)
        self.assertEqual("v2", result["selectedEdition"])
        self.assertEqual(5, result["metrics"]["evidenceLevels"]["UNKNOWN"]["records"])

    def test_local_read_is_offline_and_does_not_change_cache_bytes(self):
        cache = self.root / "cache"
        cache.mkdir()
        for version in (2, 3):
            source = self.root / f"v{version}"
            path = cache / f"signed-records-v{version}.sqlite"
            with closing(sqlite3.connect(path)) as db, db:
                db.executescript("CREATE TABLE edition(id INTEGER PRIMARY KEY,raw BLOB,sig BLOB,checked INTEGER);"
                                 "CREATE TABLE shard(path TEXT PRIMARY KEY,data BLOB);")
                db.execute("INSERT INTO edition VALUES(1,?,?,0)", ((source / "index.json").read_bytes(), (source / "index.sig").read_bytes()))
                for item in (source / "shards").rglob("*.json"):
                    db.execute("INSERT INTO shard VALUES(?,?)", (item.relative_to(source).as_posix(), item.read_bytes()))
        before = {str(path): path.read_bytes() for path in cache.iterdir()}
        with patch.object(socket, "create_connection", side_effect=AssertionError("Network is forbidden")):
            actual = coverage_map.local_snapshot(cache, self.rows)
        self.assertEqual(5, actual["metrics"]["records"])
        self.assertEqual(before, {str(path): path.read_bytes() for path in cache.iterdir()})
        original_snapshot = coverage_map._snapshot
        def concurrent_change(*args, **kwargs):
            result = original_snapshot(*args, **kwargs)
            path = cache / "signed-records-v3.sqlite"
            stat = path.stat()
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1000))
            return result
        with patch.object(coverage_map, "_snapshot", side_effect=concurrent_change):
            with self.assertRaisesRegex(ValueError, "changed during verification"):
                coverage_map.local_snapshot(cache, self.rows)
        for suffix in ("-wal", "-journal"):
            pending = cache / ("signed-records-v3.sqlite" + suffix)
            pending.write_bytes(b"pending")
            with self.assertRaisesRegex(ValueError, "journal"): coverage_map.local_snapshot(cache, self.rows)
            pending.unlink()


if __name__ == "__main__":
    unittest.main()
