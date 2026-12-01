# Pre-Codex knowledge admission review

## Accepted source and prepared corpus

The final admission is based on trusted main
`b5f23522e5f1ee2283fb16f7d4eec479638f5b8e`, the merge of PR 183. Both
qualified fixture sources are ancestors of that commit. The nine new consumer
records retain source `a8da8a6a9305329b1086d8de3eb5354e1f8c72a4` from
[native run 46624388263](https://github.com/levencode-labs/deploom-npm/actions/runs/46624388263).
The five Stage B records now bind source
`2cad91f2506a76c27555b8e4b65bd359be1c1f97` from
[native run 46625713258](https://github.com/levencode-labs/deploom-npm/actions/runs/46625713258).
Their complete original bundles are retained under
`knowledge/review/pre-codex/knowledge-qualification` and
`knowledge/review/pre-codex/stage-b-expanded-qualification`.

| Reviewed metric | Before | Prepared admission |
| --- | ---: | ---: |
| Records and distinct recommendations | 1532 | 1541 |
| Packages | 697 | 697 |
| Exact package/version transitions | 1521 | 1527 |
| Records with fixture-behavior evidence | 228 | 237 |
| Reviewed sources | 107 | 108 |
| Retained input entries | 1109 | 1173 |
| Selected adjacent-major packages with qualifying evidence | 24 / 30 | 30 / 30 |
| Selected adjacent-major packages with behavior or typecheck evidence | 22 / 30 | 30 / 30 |

The six formerly missing selected boundaries are React Testing Library 15→16,
the Vite React plugin 5→6, Vue 2→3, Angular 21→22, react-i18next 16→17 and
webpack 4→5. Separate new records also strengthen Babel 7→8, jest-dom 5→6
and TypeScript 6→7 with executed transformations, real DOM assertions, or
compiled Node/browser behavior. Existing weaker records preserve their original
scope; the new evidence does not silently reclassify them.

The [generated coverage map](../../COVERAGE.md) derives Linux coverage for
14 records, Windows and macOS for five each, Chromium for seven, and Firefox
and WebKit for two each. Actual environment combinations remain in the
qualification observations. The historical ten-leg bundle remains intact and
does not grant new coverage to records whose evidence source has changed.

The [generated priority report](../../../knowledge/review/MAJOR_MIGRATION_PRIORITIES.md)
recomputes adoption from 163 pinned manifests in 155 repositories. Its 30/30
milestone applies only to the reviewed selection and exact transitions; it is
not a percentage of ecosystem or recipient-project compatibility. Next cases
now prioritize complete pinned receiving applications, framework/plugin
interactions, runtime aliases, hydration, test-runner integrations and explicit
package-manager peer behavior.

## Final local validation

The complete cache suite passed 56 tests. The nine-contract verifier passed
eight tests, including malformed/oversized input, changed source/runtime/locks,
missing controls and false browser identity. Three cohort tests passed. The
coverage suite includes rejection of an edited receipt attempt paired with a
copied latest-jobs API identity; original successful attempt-1 receipts cannot
be relabelled as fresh attempt-2 executions.

The production shard writers and signing scripts were exercised against all
1541 records, then read by the actual legacy 0.2.33 source reader and the
CI-pinned current v2/v3 readers at
`2306152056667c4a60f2b66aa8d1dfda1ff7b365`. All three passed exact record
parity and the current query cohort. Signed missing-scope, mixed signature
domain and equal-revision replacement controls were rejected. This local test
made zero registry requests and did not claim an installed-wheel qualification
or a public signed revision; publication keeps the live identity gate.

The revised parity driver was separately replayed against the actual
`npm-v0.2.31` historical source and its 1530-record corpus with the same pinned
current reader and actual legacy reader. Historical v2/v3 parity and its
original nine supported/six unsupported queries passed. This preserves the
old fixture and cohort interpretation instead of rewriting historical data.

Reproduce the current checks from the repository root with the consumer and
dependencies pinned by `.github/actions/setup-cache-consumer`:

```sh
python -m unittest discover -s cache -v
python -m unittest discover -s ci -p test_precodex_knowledge_receipts.py -v
python -m unittest discover -s ci -p test_knowledge_query_cohorts.py -v
python ci/test_knowledge_editions.py --legacy-consumer /absolute/path/to/legacy-0.2.33-source
python cache/coverage_map.py --check
python cache/major_priorities.py --check
```

No paid model or Codex trial was used for this admission. Signed publication,
fresh installed-reader qualification and recipient-project trial outcomes
must be recorded from their own observed results.

## Signed-reader query cohort

The current corpus adds nine separately reviewed consumer contracts and extends
the retained TypeScript 6 workspace record to the qualified package-manager
matrix. The signed-reader gates exercise fourteen record IDs through the real
legacy v2, current v2 and current v3 readers. Each current reader must return
twenty supported exact-transition results and reject the target record on
twenty-two unsupported-manager queries. Other legitimate records may still
match an unsupported query.

The historical five-record cohort is unchanged: nine supported and six
unsupported-manager queries. Partial pre-Codex cohorts are rejected. The legacy
CLI requires the explicit `--current-corpus` option for the complete current
cohort. Historical tag readback copies the current parity driver into the old
source checkout, so that driver only accesses the new helper and new keyword
when its actual corpus contains the complete new cohort. The old helper and
old corpus retain their original defaults.

The root reviewer independently inspected the parity-driver diff on
2026-12-01. The executable remains the operator-selected existing absolute
legacy Python interpreter. The test script is fixed, arguments remain a list,
`shell=False` and the 60-second timeout remain unchanged, and the existing
installed-wheel origin guards remain required. The only new process option is
the literal `--current-corpus`; record text, evidence URLs and project data
cannot select a command.

The existing process-call review is narrowed to the exact revised
`ci/test_knowledge_editions.py` SHA-256:
`89a64a52a75e5f2b045a00a5c06de2296c34813ca27cf044474058b328a6006a`.
No Semgrep rule, severity, evaluator or general path exclusion was changed.

## Native evidence admission

Platform and browser coverage is derived from complete retained qualification
bundles. Original ZIP digests must match GitHub's artifact metadata, extracted
bytes must match their ZIP members, successful native job identities must match
the exact source, and the matrix verifier must reproduce the acceptance bytes.
Any record binding additionally requires the exact evidence source, transition
and declared package manager. Workflow configuration alone does not grant
coverage. Historical Stage B receipts and the schema-1 verifier remain intact.

The nine new records retain explicit consumer conditions and independent
negative controls. They do not upgrade historical module-load records by
association. Archive availability and recipient-project compatibility remain
UNKNOWN, and all guidance remains ADVISORY_ONLY.
