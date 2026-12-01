# Expanded native Stage B qualification

[Run 46625713258](https://github.com/levencode-labs/deploom-npm/actions/runs/46625713258)
completed successfully on source
`2cad91f2506a76c27555b8e4b65bd359be1c1f97`. The native aggregate verified all
**20 environment legs and 104 scenario executions**. This bundle retains the
21 original artifact ZIPs, all extracted reports and receipts, and 18 original
PNG screenshots. Every ZIP SHA-256 matches GitHub's artifact metadata, and the
source-bound verifier reproduces the original native aggregate byte for byte.

Native acceptance SHA-256:
`f5b8dd03bcc448fe408d06badb9407974d4de0384806df98d67fba3c11336f9c`.
The accepted source is an ancestor of trusted main
`b5f23522e5f1ee2283fb16f7d4eec479638f5b8e`. `SHA256SUMS` inventories every
retained file in this bundle except the checksum file itself.

| Suite | Actual combinations | Legs | Scenario executions |
| --- | --- | ---: | ---: |
| Prettier/Zod package managers | npm, Yarn PnP and pnpm on Linux, Windows and macOS | 9 | 18 |
| TypeScript composite workspace | npm, Yarn PnP and pnpm on Linux/Windows; npm on macOS | 7 | 56 |
| Coupled React/Router browser application | Chromium on Linux/Windows with desktop and emulated mobile; Firefox/Linux desktop; WebKit/macOS desktop | 4 | 30 |

Node is 24.18.0. Managers are npm 11.16.0, Yarn 4.12.0 and pnpm 10.29.3.
Runner labels, actual runner image versions and architectures are retained in
each receipt. Browser identity includes the actual installed binary digest,
launch-file digest, Playwright 1.56.1, the engine version and revision. The
WebKit/macOS report also records the application-scoped keyboard-navigation
preference and its readback; keyboard assertions remain required.

## The two real workflow attempts

Attempt 1 produced 18 successful native receipts. The two macOS Yarn/pnpm jobs
ended cancelled with no recorded runner or executed steps. The first
aggregate correctly rejected the incomplete matrix with
`MANAGERS_RESULT=abandoned`. This bundle does not infer a cancellation cause
from an unrelated run.

The failed-job rerun produced the missing two receipts in attempt 2, and the
native aggregate then accepted all 20 original reports from the same source and
workflow run. Consequently, 18 receipts retain `workflow.attempt=1` and two
retain `workflow.attempt=2`. No receipt was edited or relabelled.

GitHub's latest-jobs view represents reused successful jobs under the later
attempt even though their original artifacts retain attempt 1. The decoded
original API responses for
[attempt 1](github-jobs-attempt-1.json) and
[attempt 2](github-jobs-attempt-2.json) are therefore stored separately.
`github-observation.json` is explicitly an assembled provenance wrapper with
hash-bound references to those responses, not a synthetic combined API response.
Each retained leg points to its actual successful job and receipt attempt. The
native aggregate's own acceptance JSON remains inside its original ZIP.

## Scope and reproduction

`ci/stage_b_expanded_receipts.py` verifies this schema-2 matrix and the complete
104-scenario set. `cache/coverage_map.py` additionally verifies ZIP/member bytes,
the native API observations, actual job attempts and exact record-source bindings.
The older ten-leg bundle and schema-1 verifier remain byte-identical historical
evidence; they are not rewritten to claim the expanded matrix.

Every baseline, unfixed target, repair and negative control remains required.
The browser fixture preserves the separate partial repairs for transitions and
navigation. The TypeScript fixture keeps declaration, reference, incremental
rebuild and runnable-stale-output controls under every qualified manager.

These are synthetic consumer fixtures and advisory migration evidence. Separate
manager, OS and browser totals do not establish every possible combination.
WebKit execution is not native Safari acceptance; emulated mobile viewports are
not physical devices. Complete recipient-project acceptance and Codex outcomes
remain separate.
