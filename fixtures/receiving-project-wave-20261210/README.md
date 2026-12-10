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
