# Receiving project admission, 10 December 2026

The source of each claim is the [same immutable evidence tree](https://github.com/levencode-labs/deploom-npm/tree/0cd256261bd986fcbdd367cdee5f6ba550b77421/fixtures/receiving-project-wave-20261210).
The [original cohort](https://github.com/levencode-labs/deploom-npm/commit/48a293af51be65d0414cda05da8b6876c866d438) predates the runs. Each record covers exactly one transition and one package manager. Other direct changes in a coupled update are conditions, not extra claims.

| Case | Package | Exact transition | Manager | Record |
| --- | --- | --- | --- | --- |
| T01 | `typescript` | 4.9.5 → 5.9.2 | yarn | `receiving-20261210-t01-ts-essentials` |
| T02 | `typescript` | 5.9.2 → 6.0.3 | pnpm | `receiving-20261210-t02-vite-plugin-react` |
| R01 | `react` | 19.1.1 → 19.3.1 | pnpm | `receiving-20261210-r01-zustand` |
| R02 | `react-dom` | 19.0.0 → 19.3.1 | npm | `receiving-20261210-r02-react-testing-library` |
| V01 | `vite` | 6.3.5 → 7.1.3 | pnpm | `receiving-20261210-v01-vitesse-lite` |
| V02 | `vite` | 7.0.6 → 7.1.3 | pnpm | `receiving-20261210-v02-vite-plugin-react` |
| E01 | `eslint` | 9.15.0 → 9.33.0 | yarn | `receiving-20261210-e01-ts-essentials` |
| E02 | `@eslint/js` | 9.28.0 → 9.33.0 | npm | `receiving-20261210-e02-eslint-markdown` |
| D01 | `jsdom` | 26.1.0 → 27.0.0 | pnpm | `receiving-20261210-d01-zustand` |
| D02 | `@testing-library/jest-dom` | 5.11.6 → 6.9.1 | npm | `receiving-20261210-d02-react-testing-library` |

Acceptance includes 14 native executions and 10 manager contexts. `qualification/` retains originals, archive identities, reviewed workflow observations, the aggregate and source/runner verification inputs. `ci/receiving_wave_receipts.py` reruns the frozen collector offline and compares the complete original member manifest and summary before any row appears on the coverage map. Recheck locally with the repository's pinned cache consumer and `python cache/coverage_map.py --check`.

`branch-identity-review.json` is a premerge source/registry review of the ten exact transitions. Only the normal main-ancestor intake, signer and installed readback can qualify published data. The existing v2 and v3 contracts keep recipient applicability and dependency archive status unknown. GitHub Actions retains job artifacts for 90 days; the repository retains the reviewed ZIP bytes plus their exact size and SHA-256 independently of that expiry.

The native source wave distinguishes six cases with no migration edits from four cases with separate repairs. Original strict resolution failures, test timeouts, a network-bound font build failure and the first two cancelled macOS jobs remain in the [history folder](../../../fixtures/receiving-project-wave-20261210/history). Two repaired baselines apply the identical prerequisite on both sides. The new ten cases do not expand the historical 30/30 priority sample or prove other package managers, platforms, browser versions or receiving projects.
