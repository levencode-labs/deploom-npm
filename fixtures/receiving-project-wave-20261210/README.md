# Frozen real receiving-project wave, 2026-12-10

The ten scenarios and fourteen native cells were published in commit
`48a293af51be65d0414cda05da8b6876c866d438` before execution. Six independent
public upstream repositories are pinned. The original matrix is retained after
failures; its results are independent of the historical 30/30 subset and of
installed DepLoom runtime qualification.

`cohort-v1.json` fixes the original projects, commits, transitions, toolchain and
commands. `matrix-v1.json` fixes native and browser cells plus manager contexts.
`support-contract.json` distinguishes actual manager execution from Core's
supported authoritative proof model (pnpm and Yarn PnP do not become supported
merely because their package manager can install a receiving project).

## Reproduction

Use Node 24.22.3 and npm 11.21.3. Install the exact harness dependency lock:

```sh
npm ci --prefix fixtures/receiving-project-wave-20261210/tools --ignore-scripts --no-audit --no-fund
python fixtures/receiving-project-wave-20261210/test_receipts.py
```

Check out the selected upstream repository at the exact cohort commit. The
runner verifies its identity and overlays the retained exact manifest/lock
inputs in an isolated copy. It never regenerates locks during replay:

```sh
python fixtures/receiving-project-wave-20261210/replay.py --case E02 --source /absolute/upstream-checkout --scratch /new/isolated-copy --output /new/receipt-directory
```

Browser cells require the declared native Playwright engines:

```sh
node fixtures/receiving-project-wave-20261210/tools/node_modules/playwright/cli.js install --with-deps chromium firefox webkit
```

The GitHub workflow executes every originally declared native cell with
`fail-fast: false` and preserves all receipts, including failures, for 90 days.
Retained final receipts and their manifests are also committed to Git for durable
review. `collect.py` rejects changed plans, tools, native platforms, source
commits, log bytes, missing checks, or an attempted promotion of failed commands.
A local diagnostic with fewer engines is not a full native/browser cell receipt.

## Inputs and repairs

Upstream lock bytes are retained unchanged when present. ESLint Markdown and
React Testing Library do not commit a lock at these revisions: their baseline
locks were explicitly generated and frozen before tests, with the selected
baseline direct versions pinned. This is disclosed in the cohort and acquisition
receipts; these generated locks are not presented as upstream-published files.

`acquisition/` retains initial resolver commands and exit codes. A failed strict
resolver's produced lock is not admitted as a qualified target. Additional
`*-repair1.json` inputs record exact coupled dependency repairs separately from
the original failed target. Source/config changes, when necessary, are explicit
patches under `repairs/`. All original cases and their failures remain visible.

No new strong evidence is admitted solely because install/import succeeded.
Successful compatibility is `NO_CHANGE`; a retained failure followed by a minimal
verified repair is `PASS_REPAIRED`; baseline failures remain `BASELINE_BLOCKED`.
Every row tests the actual frozen-input digest boundary with a wrong-digest
negative. Peer-resolution failures are retained as additional controls when
observed.

The fixtures retain only harness code, locked package metadata, patches and
receipts. Upstream code is fetched by exact commit; its MIT license remains in
the isolated checkout. No credentials, private projects or model calls are used.

## Reviewed receiving contexts

The following scopes are separate from the historical 30/30 adoption sample.
`node fixtures/receiving-project-wave-20261210/check.cjs` verifies the native
ZIP bytes, job observations, exact installed identities, locks, commands, exits,
negative controls and browser assets offline. The check reads retained results;
it does not execute untrusted packages. `replay.py` is the fresh execution path.
Use `--browsers chromium` on V02 and `--browsers chromium,firefox,webkit` on V01.
Browser versions are those actually observed in the pinned Playwright builds.

| ID | Receiving project and operation | Scope or necessary repair |
| --- | --- | --- |
| T01 | ts-essentials, TypeScript 4.9.5 → 5.9.2 | Conditional type suite and emitted declarations, no application change. |
| T02 | vite-plugin-react workspace, TypeScript 5.9.2 → 6.0.3 | Align typescript-eslint, replace Node10 resolution and deprecated baseUrl, declare Node types and handle nullable browser inputs. |
| R01 | Zustand, React + React DOM 19.1.1 → 19.3.1 | Held React types, SSR, effects and subscriptions; baseline stack prerequisite below. |
| R02 | React Testing Library, React + React DOM 19.0.0 → 19.3.1 | Rendering, hydration and cleanup with held matcher stack; common test-environment prerequisite below. |
| V01 | Vitesse Lite, Vite 6.3.5 → 7.1.3 with plugin-vue 5.2.4 → 6.0.1 | Align the pre-existing Vue Macros/Volar toolchain, production CSS/chunks and real navigation in three engines; no vue-tsc claim. |
| V02 | vite-plugin-react, Vite 7.0.6 → 7.1.3 | Align pre-existing TS peer tooling. Unchanged upstream production assertions in Chromium, three serving-only tests skipped by upstream. Observer writes the connected browser's identity only. |
| E01 | ts-essentials, ESLint 9.15.0 → 9.33.0 | Typed expect-type rules on `test/**/*.display.ts`, TypeScript 4.9.5 held. |
| E02 | eslint/markdown, ESLint + @eslint/js 9.28.0 → 9.33.0 | Production plugin build, 716 Mocha rule tests, both flat configurations. Three existing content-config warnings are not errors. |
| D01 | Zustand, jsdom 26.1.0 → 27.0.0 | React 19.1.1 and Vitest 3.2.4 held; Node 24.22.3, not every Node version. |
| D02 | React Testing Library, jest-dom 5.11.6 → 6.9.1 | Replace removed `/extend-expect` setup import with the root entry. Actual Jest runtime; the consuming project's ambient Jest types require their own check. |

**Baseline prerequisites.** Original Zustand tests on Node 24 lost the inferred
`api.setState` frame name. The retained patch explicitly names the same callback
and recognizes that frame in `findCallerName`. RTL's original tests all passed
but React scheduler MessagePorts prevented process exit for 600 seconds. The
retained setup closes registered ports in `afterAll`. Both changes apply to the
same upstream commit in *every* baseline/target phase. Neither modifies assertions,
forces process exit, hides a failing test or counts as a React/jsdom migration
break. The unpatched outcomes and diagnostics remain in `history/local-attempts.zip`.

**Limits.** The first local Vitesse build timed out loading external fonts; it
is not a migration failure or accepted browser result. The common package filter
in T02/V02 reports no build script; only the actual plugin build, declarations,
compiler run or browser checks support those claims. `extra-probes.cjs` was run
as `node /path/to/extra-probes.cjs CASE_ID` inside each retained local baseline
and successful target for T01, T02, D01, E01 and E02. Its local logs include both
cold and warm incremental TypeScript builds of the real library via an explicit
additional reference/rootDir configuration, the built plugin's package export,
actual matcher usage in the SSR suite, and exact flat config ignores. They do
not turn an added probe configuration into an upstream-authored project.

**Native execution.** The original run [48505674807](https://github.com/levencode-labs/deploom-npm/actions/runs/48505674807)
retains failures, unavailable receipts and two unallocated macOS 14 jobs. The
[addendum](infrastructure-addendum-v1.json) declares macOS 15 ARM64 for the same
two cases, with no assertion or architecture change. The second run
[48507410752](https://github.com/levencode-labs/deploom-npm/actions/runs/48507410752)
is the native source for the ten scenarios. API observations are reviewed
provenance, not signatures from GitHub. The raw ZIPs, byte counts, SHA-256s,
job IDs and per-artifact expiry times live in `history/<run>/`; repository copies
remain after Actions' 90-day retention. `history/local-attempts.json` indexes
local logs including failed, interrupted and diagnostic runs. MIT texts for all
six upstream commits are retained under `licenses/`.

## Manager contexts

The separate `managers.py` runner consumes the ten predeclared `managerRows`.
Run it with `--row ROW_ID --source /upstream --core /core-at-209c5026 --scratch
/new/work --output /new/receipt`. The four npm/pnpm profiles link the exact
accepted native cell and require Core's real topology decision. pnpm's external
project workload is distinct from its unsupported authoritative proof. PnP
checks the actual `PACKAGE_MANAGER_YARN_BERRY_UNSUPPORTED` refusal against a
matching manifest and Berry lock before installation; no PnP execution is claimed.

Yarn Classic 1.22.22 and Berry 4.9.2 node-modules replay separate immutable locks
for both projects. The ESLint Markdown examples contain intentional violations:
README hashes, specific rule IDs, locations, counts and exit code 1 are the
negative oracle after a successful plugin build and 716 rule tests. The initial
Classic acquisition ignored workspaces without versions; explicit `0.0.0`
versions for the private examples and compatible `@types/minimatch` definitions
are retained separately from that original lock and failed compilation. RTL
checks the effective React provider and all 15 Jest suites. Berry's recorded
peer warnings remain visible; a verified React provider does not prove every
tooling peer. All outcomes are bound independently of the native browser cells.
