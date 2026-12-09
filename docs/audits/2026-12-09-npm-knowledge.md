# DepLoom npm and migration-knowledge audit — 2026-12-09

## Scope and source identity

Audited source: [`1f334a35df6c8a18990de57da0b5b9eb205ebf4c`](https://github.com/levencode-labs/deploom-npm/commit/1f334a35df6c8a18990de57da0b5b9eb205ebf4c).
Only DepLoom is in scope. This report does not qualify unrelated products,
corporate GitLab, private inventories or a model-assisted migration.

The local audit used Linux x64, Node 24.22.3 and CPython 3.12.16.
Cache validation used the exact MCP consumer
`2306152056667c4a60f2b66aa8d1dfda1ff7b365`, the legacy reader
`73e4bcc04ec2a2c3aa85008a94b3a6958a03012d`, complete npm Git history, and
`ci/cache-requirements.txt` installed with `--only-binary=:all: --require-hashes`.
These are source-reader checks, not installed-release acceptance.

## Findings and corrections

| ID | Priority | Finding | Correction and evidence |
| --- | --- | --- | --- |
| NPM-A01 | P2 | The scheduled `public-read.yml` relied on implicit success conditions. A failed initial public probe or released-reader verification skipped the independent modern signed-freshness reader and its diagnostic receipt. The equivalent deployment path had already been corrected in #191. | Give Python setup an explicit step ID and run the independent data-reader setup and verification when their own prerequisites succeeded and the job was not cancelled. A prior failure still fails the job. No `continue-on-error`, retry or weakened signature/freshness gate was added. |
| NPM-A02 | P2 | Importing `ci/test_knowledge_v2_consumer.py` during ordinary `unittest` discovery executed Git ancestry checks, created signing/staging state and started live npm identity requests for the corpus before test collection completed. | Move the existing integration probe into `main()` with an explicit execution guard. Preserve the standalone probe's checks. Add a regression that rejects Git, child-process, network or staging effects during import, and run it in the cache CI. The regression failed against the original source and passed after the correction. |
| NPM-A03 | P1 delivery gap | The live npm `latest` metadata still identifies 0.2.31. `ci/mcp-release.json` and the POSIX runtime lock still select published MCP 0.2.34 / Core `8c65fc7`. Recent installer and runtime fixes therefore are not delivered by the ordinary documented stable install. | Report source and publication state separately. The audit does not relabel an unqualified artifact as the stable package or rewrite the old release. A new fully qualified Core → MCP → npm release chain remains necessary. |

NPM-A03 is not a request to weaken the existing gates. The README already
explains the old stable package's private-routing and cache-only limitations.
The current source adds installed diagnostics, atomic configuration privacy,
launcher cleanup, Windows process ownership and platform-selection logic, but
those source changes alone do not update a user's existing 0.2.31 runtime.

The full cache and corpus checks found no new malformed record or broken
signature-contract defect. No knowledge record, evidence level, negative
control or original acceptance matrix was altered to improve the result.

## What the knowledge base currently proves

The generated coverage map and priority report were independently reproduced
with their normal `--check` commands.

| Measure | Prepared source corpus |
| --- | ---: |
| Records / distinct recommendations | 1,541 / 1,541 |
| Distinct packages | 697 |
| Exact package/from/to transitions | 1,527 |
| Fixture-behavior evidence | 237 records |
| Typecheck evidence | 27 records |
| Module-load evidence | 124 records |
| Source-inspection evidence | 70 records |
| Source-pinned metadata evidence | 1,083 records |
| Packages containing only source-pinned metadata evidence | 469 |
| Packages with at least one fixture-behavior record | 119 |
| Records declaring npm / pnpm / Yarn support | 1,539 / 4 / 4 |
| Records bound to retained Linux / Windows / macOS receipts | 14 / 5 / 5 |
| Records bound to retained Chromium / Firefox / WebKit receipts | 7 / 2 / 2 |

Manager and platform counts overlap. They do not establish all combinations
of managers, operating systems and browsers. The uncounted records are not
necessarily unsupported; that retained evidence is absent from this map.
1,527 records lack a retained platform qualification and 1,534 lack a retained
browser qualification under the map's explicit rules.

The original fixed frontend selection is now **30/30** packages with at least
one qualifying adjacent-major fixture-behavior or typecheck record. The older
24/30 checkpoint is historical. This milestone does not mean every breaking
change, every major boundary or arbitrary receiving projects are covered.
See [the reproducible priority report](../../knowledge/review/MAJOR_MIGRATION_PRIORITIES.md)
and [the coverage map](../coverage-map.json).

The source-level signed producer/consumer parity run verified all 1,541 records
with current v2, scoped v3 and legacy 0.2.33 v2 readers, including equal-revision
substitution and missing-scope rejection. The retained report explicitly says
`installedLegacyWheel: false`, `installedRuntime: null` and
`registryRequests: 0`; it cannot be cited as installed publication acceptance.
The parity suite retains exact and unsupported-manager queries for the Stage B
cohort rather than inferring support from metadata.

## Public service observations

On this audit's first independent live public probe:

- OSV, history and knowledge pointers each returned a successful initial read
  and an empty conditional 304 response.
- The selected OSV release was
  `osv-1796736833-2f40c323c5e6a225`.
- The compressed database was 7,416,814 bytes and contained 236,495 advisory
  rows. Manifest binding, compressed size and SHA-256, bounded decompression,
  SQLite integrity, row count and more than 48 hours remaining freshness all
  passed.
- This current successful observation does not assign a root cause to older
  HTTP 503 or ETag failures and does not erase their retained evidence.

Relevant remote observations:
[OSV publication](https://github.com/levencode-labs/deploom-npm/actions/runs/48087202099),
[Pages publication](https://github.com/levencode-labs/deploom-npm/actions/runs/48087399700),
[scheduled readback](https://github.com/levencode-labs/deploom-npm/actions/runs/48134734134).

The independent live signed v2/v3 source-reader readback also passed on its
first run. Both editions were revision **95**, contained all **1,541** records,
had valid production signatures and signed **FRESH** lifetimes, and every live
shard reproduced the exact reviewed source corpus. The v2 index SHA-256 was
`6eb078059779f9eb50f2d5877fc15ac5b4e3bfa4a26e8cc24fd2b755cf679ced`; the v3 index
SHA-256 was `7d69aa13dbef3b63581c0663e6e77866cc77e1421efee9a2705558a4590ca664`.
The receipt and reproduction harness are retained in the evidence folder.
The reader was exact MCP source `12a0cb448c61a4c8dac3c2598b602d2c428aa2f8`;
this is live source-reader observation, not installed npm release acceptance.

## Verification

| Check | Result | Scope |
| --- | --- | --- |
| `npm test` | 38 passed, zero failed/skipped | Existing local Node suite; Linux x64 |
| Cache `unittest` suite | 56 passed | Exact consumer and hash-locked cache dependencies |
| CI unit suite, including new import regression | 75 passed | Source-level unit tests, original assertions intact |
| New import regression against original script | Expected FAIL | Original script invoked Git during import |
| `coverage_map.py --check` | PASS | Source hashes, retained evidence, deterministic generated map |
| `major_priorities.py --check` | PASS, 30/30 strong | Fixed original selection and pinned manifest sample |
| Signed producer/reader parity | PASS, 1,541 records | Source readers; no npm metadata requests |
| Postmerge candidate unit controls | 13 passed | Synthetic artifact identity and tamper controls |
| Codex-trial controller unit controls | 65 passed | No model runs or API credit use |
| Live public pointer/OSV probe | PASS | One probe, no rerun to obtain green |
| Live v2/v3 production signatures, freshness and complete corpus | PASS, r95 / 1,541 each | Exact modern source reader; first run, all live shards |
| Native four-platform package qualification | Not run locally | Requires original Linux x64/ARM64, macOS ARM64, Windows x64 CI |

The first broad CI collection was stopped after confirming the old import-time
integration probe. After the fix, one exploratory invocation used `PYTHONPATH`
and correctly hit an installed-identity unit test's forbidden-environment
precondition. A subsequent stdin-based collector hit a multiprocessing spawn
limitation. The final collector ran from a real file, inserted the declared
source paths for unit tests, left `PYTHONPATH` unset and passed all 75 tests.
No installed origin/hash verification was disabled; none of those unit runs
is represented as an installed-runtime proof.

Full local logs and small receipts are retained in
[the evidence directory](2026-12-09/npm-evidence/).

## Priority improvements and new knowledge

### P1 — deliver the qualified runtime and preserve its evidence

Complete the new source chain and the original native package matrix before
updating the stable npm release. Acceptance must bind a single exact Core SHA,
MCP SHA/wheel digest, Skill digest and npm SHA to all four archives, then read
back those actual published bytes. Retain the genuine previous release for
setup → update → rollback and all supported client smoke checks. API-funded
agent runs are not a prerequisite for this release engineering work.

The current postmerge qualification is explicitly staged as npm 0.2.32 / MCP
0.2.35 / Core 0.1.23. Its `qualification/postmerge-cli/stage.py` pins a completed
historical MCP artifact; new fixes require a new accepted artifact identity,
not a guessed hash or a branch name. Update the source qualification pin only
after the exact new MCP CI artifact passes. Keep the published 0.2.34 release
lock and immutable Stage A proofs intact until the new release exists.

The existing `installed_release_guard.py` deliberately admits only the exact
Stage A tuple. Introducing a new stable tuple requires a separate current
release contract and corresponding readback tests while retaining historical
Stage A acceptance. Blindly changing that constant or putting an unpublished
wheel into `ci/mcp-release.json` would erase the distinction being audited.

### P1 — use the existing knowledge in complete receiving projects

The largest next gain is to deepen evidence for common existing cards. Use the
pinned adoption sample, not the raw record count, to select full projects:

| Priority case | Why it is useful | Required receiving-project acceptance |
| --- | --- | --- |
| TypeScript workspace compiler transition | 115 sample repositories; aliases, project references and build-tool consumers interact | Exact workspace lock, real build and declaration output, package exports, incremental rebuild and Node/browser import checks |
| React / React DOM with router and test stack | 88 sample repositories for each React package; independent upgrades can hide integration failures | Hydration, effects, root APIs, routed interactions and real Jest/Vitest DOM assertions with coupled exact peer versions |
| Vite with React/Vue plugins | 73 Vite and 30 React-plugin sample repositories | Full plugin pipeline, Fast Refresh, production chunks/source maps/CSS assets and explicit held-peer negative control |
| ESLint flat-config/plugin graph | 82 sample repositories | Real flat-config evaluation, typed rules, ignores and expected diagnostics with pinned plugin peers |
| Vitest/Jest + Testing Library + jsdom | 72 Vitest, 55 jsdom, 51 React Testing Library sample repositories | Real tests, DOM peer policy, matcher types, exact supported Node patch level and manager-specific resolution |

For every addition require a frozen baseline, a target-only failure or clearly
specified changed behavior, the minimal migration, a passing exact replay,
negative controls and retained source/archive/toolchain identities. A source
inspection or import success must not become a behavioral claim.

### P2 — widen the dimensions that are currently sparse

Extend the nine newly admitted major-contract cases to Windows and relevant
browser/manager combinations. Begin with path/case behavior, asset URLs,
process cleanup and native package constraints. Add pnpm isolated layout and
Yarn PnP where the migration actually depends on peers or module resolution;
four manager-labelled records cannot represent the whole corpus.

Keep the original three-case Vue/Vite research matrix in
[#156](https://github.com/levencode-labs/deploom-npm/issues/156). Its harness
failed after observing the required held-peer rejection. Repair and replay
that same fixed scope before admitting it; other green Vue cards do not close
that case.

### P2 — measure recommendation usefulness and avoid redundant work

Report exact-transition hits, major-line candidates, no-match results and
verified receiving-project outcomes separately. Add a priority view for the
469 metadata-only packages instead of increasing the count without improving
what a developer can safely act on. Keep package identity, evidence level and
required verification visible in tool responses.

The corpus sharding, immutable hashes and producer's per-invocation source
memoization are already useful. Future caching work should measure cold/warm
bytes, latency, request counts and hit rates against fixed corpus and project
identities. Preserve signature, anti-rollback and freshness checks and count
external availability failures as failures, not performance wins.

## Explicitly held work

[Draft #192](https://github.com/levencode-labs/deploom-npm/pull/192) states
"Test-only draft. Do not merge or publish." It tests a newer Codex CLI and
refreshed data without a model. This audit does not merge or reinterpret that
draft. Paid model sessions and the 24-assignment A/B plan were not executed.
No private data, credentials or user projects were sent to public services.
