"""Check 20 exact transitions and three bounded contexts on the verified v4 reader."""
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from verify_typed_edition import require


# This receiving-project cohort has independent behavior/typecheck receipts.
RECEIVING = (
    ("receiving-20261210-t01-ts-essentials", ("typescript", "4.9.5", "5.9.2"), "yarn", "1.22.22"),
    ("receiving-20261210-t02-vite-plugin-react", ("typescript", "5.9.2", "6.0.3"), "pnpm", "10.14.0"),
    ("receiving-20261210-r01-zustand", ("react", "19.1.1", "19.3.1"), "pnpm", "9.15.5"),
    ("receiving-20261210-r02-react-testing-library", ("react-dom", "19.0.0", "19.3.1"), "npm", "11.21.3"),
    ("receiving-20261210-v01-vitesse-lite", ("vite", "6.3.5", "7.1.3"), "pnpm", "10.12.1"),
    ("receiving-20261210-v02-vite-plugin-react", ("vite", "7.0.6", "7.1.3"), "pnpm", "10.14.0"),
    ("receiving-20261210-e01-ts-essentials", ("eslint", "9.15.0", "9.33.0"), "yarn", "1.22.22"),
    ("receiving-20261210-e02-eslint-markdown", ("@eslint/js", "9.28.0", "9.33.0"), "npm", "11.21.3"),
    ("receiving-20261210-d01-zustand", ("jsdom", "26.1.0", "27.0.0"), "pnpm", "9.15.5"),
    ("receiving-20261210-d02-react-testing-library", ("@testing-library/jest-dom", "5.11.6", "6.9.1"), "npm", "11.21.3"),
)
# These observations supplement historical fixture checks.
AMBIGUOUS_LOCKS = (
    ("react19-snapshot-classifier", ("react", "18.3.1", "19.3.0"),
     ("pretty-format", "29.7.0", "react-is", "19.3.0", "18.3.1")),
    ("react-dom19-transition-ref", ("react-dom", "18.3.1", "19.3.0"),
     ("ui-library", "1.0.0", "react-transition-group", "2.9.0", "4.4.5")),
    ("precodex-testing-library16-explicit-dom-peer", ("@testing-library/react", "15.0.7", "16.3.3"),
     ("@testing-library/react", "15.0.7", "react", "19.3.0", "18.3.1")),
)
SOURCES = (
    ("batch004-typescript-5.1.6-5.2.2", ("typescript", "5.1.6", "5.2.2"),
     "ts-module-resolution", "tsconfig.json",
     '{"compilerOptions":{"moduleResolution":"node16","module":"esnext"}}',
     '{"compilerOptions":{"module":"esnext"}}',
     '{"extends":"./shared.json","compilerOptions":{"moduleResolution":"node16","module":"esnext"}}'),
    ("github-api-vite-5.0.0-6.0.0", ("vite", "5.0.0", "6.0.0"),
     "vite-resolve-conditions", "vite.config.mjs",
     "export default {resolve:{conditions:['custom']}};",
     "export default {resolve:{dedupe:['vue']}};",
     "export default makeConfig({resolve:{conditions:['custom']}});"),
    ("precodex-babel8-transform-and-execute-consumer", ("@babel/core", "7.0.0", "8.0.0"),
     "babel-commonjs-load", "transform.js",
     "const babel = require('@babel/core'); babel.transformSync('const x = 1');",
     "import {transformSync} from '@babel/core'; transformSync('const x = 1');",
     "const babel = require(process.env.TRANSFORMER); babel.transformSync('const x = 1');"),
    ("typescript7-baseurl", ("typescript", "6.0.2", "7.0.2"), "ts7-baseurl", "tsconfig.json",
     '{"compilerOptions":{"baseUrl":"."}}', '{"compilerOptions":{"strict":true}}',
     '{"extends":"./shared.json","compilerOptions":{"baseUrl":"."}}'),
    ("batch004-prettier-2.8.8-3.0.0", ("prettier", "2.8.8", "3.0.0"), "prettier-format-call", "format.mjs",
     "import {format as formatSource} from 'prettier'; formatSource('let x=1').trim();",
     "import {format} from 'prettier'; function render(format) { return format('let x=1'); }",
     "const formatter = await import(process.env.FORMATTER); formatter.format('let x=1');"),
    ("vite8-vue-runtime-chunks", ("vite", "7.3.6", "8.3.8"), "vite-manual-chunks", "vite.config.mjs",
     "export default {build:{rollupOptions:{output:{manualChunks:{vue:['vue']}}}}};",
     "export default {build:{target:'esnext'}};",
     "export default makeConfig({build:{rollupOptions:{output:{manualChunks:{vue:['vue']}}}}});"),
    ("vitest5-hoisted-mocks", ("vitest", "4.1.10", "5.0.0"), "vitest-vi-binding", "mock.test.mjs",
     "import {vi} from 'vitest'; export function arrange() { vi.mock('./dep.mjs'); }",
     "import {it} from 'vitest'; it('runs', () => {});",
     "const {vi} = await import(process.env.MOCK_RUNNER); vi.mock('./dep.mjs');"),
    ("zod4-record-key-schema", ("zod", "3.25.76", "4.6.7"), "zod-record-call", "schema.mjs",
     "import {record, string} from 'zod'; export const schema = record(string());",
     "import {record} from 'zod'; export function schema(record) { return record('local'); }",
     "const {record} = await import(process.env.SCHEMA_LIB); export const schema = record();"),
    ("user-event14-await-interactions", ("@testing-library/user-event", "13.5.0", "14.6.7"),
     "user-event-input-call", "input.test.mjs",
     "import userEvent from '@testing-library/user-event'; userEvent.type(input, 'text');",
     "import userEvent from '@testing-library/user-event'; function simulate(userEvent) { userEvent.tab(); }",
     "const userEvent = (await import(process.env.INPUT_MODULE)).default; userEvent.tab();"),
    ("precodex-angular22-create-ng-module-consumer", ("@angular/core", "21.2.17", "22.2.3"),
     "angular-ng-module-ref", "bootstrap.mjs",
     "import {createNgModuleRef as create} from '@angular/core'; create(FeatureModule, injector);",
     "import {createNgModule} from '@angular/core'; createNgModule(FeatureModule, injector);",
     "const angular = await import(process.env.CORE_MODULE); angular.createNgModuleRef(FeatureModule, injector);"),
)
STATES = ("APPLICABLE", "NOT_APPLICABLE", "UNKNOWN")


def validate_cohort(rows):
    by_id = {row["id"]: row for row in rows}
    cohort = [(id_, query, manager, "tested-manager") for id_, query, manager, _ in RECEIVING]
    cohort.extend((id_, query, "npm", rule) for id_, query, rule, *_ in SOURCES)
    require(len(cohort) == len({query for _, query, _, _ in cohort}) == 20,
            "Expected 20 distinct exact transitions")
    for id_, (package, before, after), manager, rule in cohort:
        row = by_id[id_]
        require(row["package"] == package and {"from": before, "to": after} in row["verifiedTransitions"]
                and manager in row["packageManagers"]
                and row["evidenceScope"]["level"] in {"typecheck", "fixture-behavior"},
                f"{id_}: exact transition or existing behavior/typecheck evidence differs")
        predicate, = [p for p in row["applicability"]["predicates"] if p["id"] == rule]
        require(predicate["coverage"] == "PARTIAL", f"{id_}: full applicability was not established")
    for id_, _, _ in AMBIGUOUS_LOCKS:
        require("applicability" not in by_id[id_], f"{id_}: unresolved dependency owner gained a predicate")
    return {id_: by_id[id_] for id_, _, _, _ in cohort}


def write_project(project, query, manager, *, version=None, mixed_lock=None, source=None):
    project.mkdir(parents=True)
    package, before, _ = query
    deps = {package: before}
    if mixed_lock:
        owner, owner_version, dependency, visible, nested = mixed_lock
        deps.update({owner: owner_version, dependency: visible})
    manifest = {"name": "typed-context", "version": "1.0.0", "devDependencies": deps}
    if version:
        manifest["packageManager"] = f"{manager}@{version}"
    (project / "package.json").write_text(json.dumps(manifest), encoding="utf-8")
    if manager == "npm":
        packages = {"": manifest, **{f"node_modules/{name}": {"version": resolved}
                                      for name, resolved in deps.items()}}
        if mixed_lock:
            packages[f"node_modules/{owner}"]["dependencies"] = {dependency: nested}
            packages[f"node_modules/{owner}/node_modules/{dependency}"] = {"version": nested}
        (project / "package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": packages}),
                                                   encoding="utf-8")
    elif manager == "yarn":
        (project / "yarn.lock").write_text("# yarn lockfile v1\n", encoding="utf-8")
    else:
        (project / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\nimporters:\n  .: {}\n", encoding="utf-8")
    if source:
        (project / source[0]).write_text(source[1], encoding="utf-8")


def check_cohort(database, edition, rows):
    from deploom_mcp import __version__ as reader_version
    from deploom_mcp.knowledge_observations import enrich
    from deploom_mcp.knowledge_predicates import evaluate
    from deploom_mcp.shared_knowledge_evidence import lookup_evidence

    release = tuple(int(part) for part in reader_version.split("+", 1)[0].split("."))
    require(len(release) == 3, "Expected a stable version of the installed MCP reader")
    pnpm_root_observation = release >= (0, 2, 37)
    cohort = validate_cohort(rows)
    evidence = {}
    controls = {}

    def read(project, id_, query, manager, variant):
        write_project(project, query, manager, **variant)
        before = {p.name: p.read_bytes() for p in project.iterdir()}
        response = lookup_evidence(
            database, *query, package_manager=manager, record_id=id_, project_path=str(project),
            snapshot_schema=4, snapshot_revision=edition["revision"], snapshot_sha256=edition["indexSha256"],
        )
        require(response["ok"] and response["status"] == "found" and response["authority"] == "ADVISORY_ONLY"
                and response["snapshotSchema"] == 4 and response["freshness"] == "FRESH",
                f"{id_}: candidate evidence lookup failed for {project.name}")
        record, = response["knowledge"]
        applicability = record["applicability"]
        require(record["matchStrength"] == "verified-exact-transition" and applicability["requiresProjectVerification"]
                and applicability["nextProjectCheck"], f"{id_}: lost recipient verification boundary")
        require(before == {p.name: p.read_bytes() for p in project.iterdir()},
                f"{id_}: context inspection modified the recipient")
        return response, applicability

    def check(root, id_, query, manager, rule_id, variants, *, receiving=False):
        for state, variant in zip(STATES, variants, strict=True):
            project = root / id_ / state
            response, applicability = read(project, id_, query, manager, variant)
            rule, = [p for p in applicability["predicateResults"] if p["predicateId"] == rule_id]
            pnpm = manager == "pnpm"
            expected = "UNKNOWN" if pnpm and not pnpm_root_observation else state
            require(rule["status"] == expected, f"{id_}: {state} yielded {rule['status']} / {rule['reason']}")
            if pnpm:
                project_context = response["projectObservation"]
                if pnpm_root_observation and state != "UNKNOWN":
                    require(project_context.get("status") == "OBSERVED" and project_context.get("manager") == "pnpm"
                            and project_context.get("managerBasis") == "LOCAL_PNPM_DECLARATION"
                            and project_context.get("managerVersion") == variant["version"]
                            and "workspaceMode" not in project_context,
                            f"{id_}: missing bounded pnpm declaration for {state}")
                else:
                    require(project_context.get("status") == "UNAVAILABLE"
                            and project_context.get("reason") == "unsupported-manager",
                            f"{id_}: unsupported pnpm route changed for {state}")
                if not pnpm_root_observation:
                    # The older reader can check a supplied clause but does not observe this route.
                    predicate, = [p for p in cohort[id_]["applicability"]["predicates"] if p["id"] == rule_id]
                    supplied = enrich({"status": "OBSERVED", "manager": "pnpm"}, project, [predicate])
                    observed = evaluate(predicate, supplied, query[0])
                    require(observed["status"] == state, f"{id_}: pnpm predicate contract differs")
            if not receiving or pnpm:
                require(applicability["status"] == ("NOT_APPLICABLE" if expected == "NOT_APPLICABLE" else "UNKNOWN")
                        and any(row.get("reason") == "PARTIAL_NARRATIVE_COVERAGE"
                                for row in applicability["unknownConditions"]),
                        f"{id_}: partial observation hid an unverified narrative condition")
            evidence.setdefault(id_, {})[state] = {"readerStatus": rule["status"], "reason": rule["reason"]}

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        state_dir = root / "state"
        state_dir.mkdir()
        with patch.dict(os.environ, DEPLOOM_MCP_STATE_DIR=str(state_dir), DEPLOOM_MCP_LOCAL_CACHE_ONLY="1",
                        DEPLOOM_MCP_MIGRATION_OFFLINE="1", npm_config_offline="true"):
            for id_, query, manager, version in RECEIVING:
                check(root, id_, query, manager, "tested-manager",
                      ({"version": version}, {"version": version.split(".")[0] + ".0.0"}, {}), receiving=True)
            for id_, query, rule, filename, positive, contrary, unknown in SOURCES:
                check(root, id_, query, "npm", rule,
                      ({"source": (filename, src)} for src in (positive, contrary, unknown)))
            for id_, query, mixed_lock in AMBIGUOUS_LOCKS:
                response, applicability = read(root / id_ / "mixed-lock", id_, query, "npm",
                                               {"mixed_lock": mixed_lock})
                require(response["projectObservation"]["status"] == "OBSERVED"
                        and applicability["status"] == "UNKNOWN" and not applicability["contradictedConditions"]
                        and applicability["unknownConditions"]
                        and applicability["semanticConditionsReason"] == "SEMANTIC_CONDITION_NOT_MACHINE_VERIFIED",
                        f"{id_}: a root dependency version decided an unresolved nested owner")
                owner, _, dependency, visible, nested = mixed_lock
                controls[id_] = {"readerStatus": applicability["status"],
                                 "reason": applicability["semanticConditionsReason"],
                                 "owner": owner, "dependency": dependency, "rootVersion": visible,
                                 "nestedVersion": nested}
    return {"typedContexts": evidence, "mixedLockControls": controls}
