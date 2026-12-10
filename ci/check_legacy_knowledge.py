"""Run under the separately pinned 0.2.33 source to prove v2 compatibility."""
import argparse
import hashlib
import json
import tempfile
import importlib.metadata
import os
from functools import partial
from pathlib import Path

from deploom_mcp import __version__, shared_records, shared_records_v2


STAGE_B_CASES = (
        ("prettier", "2.8.8", "3.0.0", "stageb-prettier3-async-package-managers", ("npm", "yarn", "pnpm")),
        ("zod", "3.25.76", "4.6.7", "stageb-zod4-issues-package-managers", ("npm", "yarn", "pnpm")),
        ("typescript", "5.9.2", "6.0.3", "stageb-typescript6-composite-workspace", ("npm",)),
        ("react-dom", "18.3.1", "19.3.0", "stageb-react-dom19-coupled-browser-transition", ("npm",)),
        ("react-router-dom", "6.30.3", "7.18.4", "stageb-react-router7-coupled-browser-splat", ("npm",)),
)
PRECODEX_CASES = (
    ("@testing-library/react", "15.0.7", "16.3.3", "precodex-testing-library16-explicit-dom-peer", ("npm",)),
    ("@vitejs/plugin-react", "5.1.2", "6.0.1", "precodex-vite-react6-explicit-babel-transform", ("npm",)),
    ("vue", "2.7.16", "3.5.45", "precodex-vue3-create-app-consumer", ("npm",)),
    ("@angular/core", "21.2.17", "22.2.3", "precodex-angular22-create-ng-module-consumer", ("npm",)),
    ("react-i18next", "16.5.8", "17.0.13", "precodex-react-i18next17-generated-resource-key", ("npm",)),
    ("webpack", "4.38.0", "5.106.2", "precodex-webpack5-browser-path-and-asset", ("npm",)),
    ("@babel/core", "7.0.0", "8.0.0", "precodex-babel8-transform-and-execute-consumer", ("npm",)),
    ("@testing-library/jest-dom", "5.17.0", "6.1.5", "precodex-jest-dom6-real-dom-matchers", ("npm",)),
    ("typescript", "6.0.2", "7.0.2", "precodex-typescript7-runtime-alias-consumers", ("npm",)),
)


RECEIVING_CASES = (
    ('typescript', '4.9.5', '5.9.2', 'receiving-20261210-t01-ts-essentials', ('yarn',)),
    ('typescript', '5.9.2', '6.0.3', 'receiving-20261210-t02-vite-plugin-react', ('pnpm',)),
    ('react', '19.1.1', '19.3.1', 'receiving-20261210-r01-zustand', ('pnpm',)),
    ('react-dom', '19.0.0', '19.3.1', 'receiving-20261210-r02-react-testing-library', ('npm',)),
    ('vite', '6.3.5', '7.1.3', 'receiving-20261210-v01-vitesse-lite', ('pnpm',)),
    ('vite', '7.0.6', '7.1.3', 'receiving-20261210-v02-vite-plugin-react', ('pnpm',)),
    ('eslint', '9.15.0', '9.33.0', 'receiving-20261210-e01-ts-essentials', ('yarn',)),
    ('@eslint/js', '9.28.0', '9.33.0', 'receiving-20261210-e02-eslint-markdown', ('npm',)),
    ('jsdom', '26.1.0', '27.0.0', 'receiving-20261210-d01-zustand', ('pnpm',)),
    ('@testing-library/jest-dom', '5.11.6', '6.9.1', 'receiving-20261210-d02-react-testing-library', ('npm',)),
)


def uses_current_contracts(rows):
    """Keep the historical five-card cohort separate; reject partial new cohorts."""
    observed = {row["id"] for row in rows if row["id"].startswith("precodex-")}
    if not observed:
        return False
    assert observed == {row[3] for row in PRECODEX_CASES}, ("Incomplete pre-Codex cohort", observed)
    return True


def _check_queries(lookup, schema, cases, counts, *, typecheck_ids=()):
    """Find exact advisory cards and reject unsupported managers via the real reader."""
    assert schema in (2, 3), schema
    exact_queries = unsupported_queries = 0
    for package, before, after, identity, supported in cases:
        for manager in ("npm", "yarn", "pnpm"):
            query = (schema, package, before, after, manager, identity)
            hit = lookup(package, before, after, manager=manager)
            assert hit is not None and hit["ok"] is True, (query, hit)
            assert hit["snapshotSource"] == "verified-pages" and hit["snapshotSchema"] == schema, (query, hit)
            assert hit["authority"] == "ADVISORY_ONLY" and hit["recipes"] == [], (query, hit)
            selected = [row for row in hit["knowledge"] if row["id"] == identity]
            if manager not in supported:
                # Other admitted cards may legitimately match this query.
                assert hit["status"] in {"found", "no-matching-record"}, (query, hit)
                assert not selected, (query, selected)
                unsupported_queries += 1
                continue
            assert hit["status"] == "found" and len(selected) == 1, (query, hit)
            card = selected[0]
            assert card["package"] == package and card["matchStrength"] == "verified-exact-transition", (query, card)
            assert card["authority"] == "ADVISORY_ONLY" and card["requiresProjectVerification"] is True, (query, card)
            # The released reader predates testedTransition; its evidence claim
            # still carries the exact tested endpoints without executable recipes.
            claim = card["evidence"]["claim"]
            assert (claim["package"], claim["from"], claim["to"]) == (package, before, after), (query, claim)
            if schema == 3:
                scope = card["evidenceScope"]
                expected_level = "typecheck" if identity in typecheck_ids else "fixture-behavior"
                assert scope["level"] == expected_level, (query, scope)
                assert (scope["archiveStatus"], scope["projectStatus"]) == ("UNKNOWN", "UNKNOWN"), (query, scope)
                assert scope["conditionsRequired"] is True, (query, scope)
            exact_queries += 1
    assert (exact_queries, unsupported_queries) == counts
    return {"schema": schema, "records": len(cases), "exactQueries": exact_queries,
            "unsupportedManagerQueries": unsupported_queries}


def check_receiving_queries(lookup, schema, rows):
    """Ten separate recipient contracts. Historical source replays keep their original checks."""
    observed = {row["id"] for row in rows if row["id"].startswith("receiving-20261210-")}
    if not observed:
        return None
    assert observed == {case[3] for case in RECEIVING_CASES}, ("Incomplete receiving-project cohort", observed)
    types = {case[3] for case in RECEIVING_CASES if case[0] == "typescript"}
    return _check_queries(lookup, schema, RECEIVING_CASES, (10, 20), typecheck_ids=types)


def check_stage_b_queries(lookup, schema):
    """The unchanged historical five-card, nine-exact-query cohort."""
    return _check_queries(lookup, schema, STAGE_B_CASES, (9, 6))


def check_current_corpus_queries(lookup, schema):
    """Expanded Stage B and all nine separately admitted behavior contracts."""
    stage_b = tuple((*row[:4], ("npm", "yarn", "pnpm")) if row[0] == "typescript" else row
                    for row in STAGE_B_CASES)
    return _check_queries(lookup, schema, stage_b + PRECODEX_CASES, (20, 22))


def check_v2_queries(site, cache, *, intermediate=False, replacement_control=True, current_corpus=False):
    """Preserve the original cross-repository v2 gates for either reader."""
    raw_index = (site / "index.json").read_bytes()
    signature = (site / "index.sig").read_bytes()
    index = shared_records_v2.verified_index(raw_index, signature)
    resources = {shared_records_v2.BASE + "index.json": raw_index,
                 shared_records_v2.BASE + "index.sig": signature}
    for descriptors in index["buckets"].values():
        for desc in descriptors:
            resources[shared_records_v2.BASE + desc["path"]] = (site / desc["path"]).read_bytes()
    requests = []
    absent_legacy_sidecars = {shared_records_v2.BASE + name for name in ("freshness.json", "freshness.sig")}
    def fetch(url, limit, etag=None):
        if url in absent_legacy_sidecars:
            raise FileNotFoundError(url)
        assert url in resources, "Unexpected outbound URL: " + url
        requests.append(url)
        raw = resources[url]
        assert len(raw) <= limit
        return raw, None
    assert shared_records_v2.refresh(cache, fetch=fetch)
    hit = shared_records.lookup(cache, "react-dom", "18.2.0", "18.3.1")
    assert hit["snapshotSource"] == "verified-pages", hit
    assert hit["snapshotSchema"] == 2 and hit["status"] == "found", hit
    assert hit["recipes"] == [], hit
    assert any(row["id"] == "align-react-renderers" and row["kind"] == "incompatibility"
               and row["matchStrength"] == "verified-exact-transition" for row in hit["knowledge"]), hit
    trial = shared_records.lookup(cache, "react-dom", "18.1.0", "18.3.2")
    assert any(row["id"] == "align-react-renderers" and row["matchStrength"] == "major-line-candidate"
               and row["requiresProjectVerification"] is True for row in trial["knowledge"]), trial
    outside = shared_records.lookup(cache, "react-dom", "17.0.0", "18.3.1")
    assert outside["snapshotSource"] == "verified-pages", outside
    assert outside["status"] in {"found", "no-matching-record"}, outside
    if intermediate:
        # The reviewed new matcher composes distinct crossed transitions. Its
        # target-boundary guard must still exclude guidance not yet reached.
        assert any(row["id"] == "align-react-renderers"
                   and row["matchStrength"] == "intermediate-transition-candidate"
                   and row["requiresProjectVerification"] is True for row in outside["knowledge"]), outside
        outside = shared_records.lookup(cache, "react-dom", "17.0.0", "18.3.0")
    assert all(row["id"] != "align-react-renderers" for row in outside["knowledge"]), outside
    assert len(requests) == 2 + sum(map(len, index["buckets"].values()))
    check = check_current_corpus_queries if current_corpus else check_stage_b_queries
    stage_b = check(partial(shared_records_v2.lookup, cache), 2)
    if not replacement_control:
        return stage_b
    # Both files are produced with the same test key by the real v2 signer.
    resources[shared_records_v2.BASE + "index.json"] = (site / "equal-revision.json").read_bytes()
    resources[shared_records_v2.BASE + "index.sig"] = (site / "equal-revision.sig").read_bytes()
    replacement = shared_records_v2.verified_index(resources[shared_records_v2.BASE + "index.json"],
                                                  resources[shared_records_v2.BASE + "index.sig"])
    assert replacement["revision"] == index["revision"] and replacement != index
    assert not shared_records_v2.refresh(cache, fetch=fetch)
    assert shared_records.lookup(cache, "react-dom", "18.2.0", "18.3.1")["status"] == "found"
    return stage_b


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("pin", type=Path)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--signed-candidate", action="store_true",
                        help="Read actual signed deployment bytes; replacement negatives run in full parity separately")
    parser.add_argument("--installed", action="store_true")
    parser.add_argument("--current-corpus", action="store_true",
                        help="Require all fourteen current consumer contracts; retain historical defaults otherwise")
    args = parser.parse_args()
    assert __version__ == "0.2.33", __version__
    if args.installed:
        import deploom_mcp
        assert not os.environ.get("PYTHONPATH"), "Legacy installed gate forbids source PYTHONPATH"
        dist = importlib.metadata.distribution("deploom-mcp")
        root = Path(deploom_mcp.__file__).resolve().parent
        assert root == Path(dist.locate_file("deploom_mcp")).resolve()
        assert root.parent.name in {"site-packages", "dist-packages"} and dist.version == "0.2.33"
        direct = json.loads(dist.read_text("direct_url.json"))
        from installed_release_guard import verify_direct_url
        verify_direct_url(direct, {
            "url": "https://github.com/levencode-labs/deploom-mcp/releases/download/v0.2.33/deploom_mcp-0.2.33-py3-none-any.whl",
            "sha256": "6b500635388342d959b4013947dec99a4fbfaaea53e75aa27f9bbf6ef1404167",
        })
    shared_records_v2.public_key_file = args.pin
    expected = json.loads(args.corpus.read_bytes())["records"]
    assert uses_current_contracts(expected) == args.current_corpus, "Explicit query cohort differs from supplied corpus"
    site = args.site / "v2"
    index = shared_records_v2.verified_index((site / "index.json").read_bytes(), (site / "index.sig").read_bytes())
    assert index["sourceSha256"] == hashlib.sha256(args.corpus.read_bytes()).hexdigest()
    actual = []
    for bucket, descriptors in index["buckets"].items():
        for desc in descriptors:
            actual.extend(shared_records_v2.verified_shard((site / desc["path"]).read_bytes(), desc, bucket))
    assert sorted(actual, key=lambda row: row["id"]) == sorted(expected, key=lambda row: row["id"])
    assert not any("evidenceScope" in row for row in actual)
    with tempfile.TemporaryDirectory() as cache:
        stage_b = check_v2_queries(site, Path(cache), replacement_control=not args.signed_candidate,
                                  current_corpus=args.current_corpus)
        receiving = check_receiving_queries(partial(shared_records_v2.lookup, Path(cache)), 2, actual)
    try:
        shared_records_v2.verified_index((args.site / "v3/index.json").read_bytes(),
                                         (args.site / "v3/index.sig").read_bytes())
    except shared_records_v2.ERRORS:
        pass
    else:
        raise AssertionError("Legacy v2 reader accepted a v3 signature domain")
    print(json.dumps({"legacyConsumer": __version__, "schema": 2, "records": len(actual),
                      "exactRecordParity": True, "crossDomainRejected": True,
                      "lookupSemantics": True,
                      "equalRevisionRejected": "covered-by-separate-full-parity" if args.signed_candidate else True,
                      "installedLegacyWheel": args.installed,
                      "stageBLookups": stage_b, "receivingProjectLookups": receiving}, sort_keys=True))


if __name__ == "__main__":
    main()
