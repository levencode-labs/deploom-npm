# DepLoom knowledge coverage

Generated from verified inputs. [JSON](coverage-map.json).

The prepared corpus does not establish publication or installation in a local client. Guidance remains ADVISORY_ONLY; recipient-project verification is required.

| Metric | Count |
| --- | ---: |
| Records | 1551 |
| Distinct recommendations | 1551 |
| Merged records | 0 |
| Packages | 697 |
| Exact transitions | 1535 |

## Receiving projects: separate 10 December 2026 wave

One edition with and without ten reviewed cards from six public projects. The historical 30/30 sample remains separate. Strong evidence means behavior or typecheck.

| Metric | Before | After | Change |
| --- | ---: | ---: | ---: |
| Records | 1541 | 1551 | +10 |
| Packages | 697 | 697 | +0 |
| Exact transitions | 1527 | 1535 | +8 |
| Distinct recommendations | 1541 | 1551 | +10 |
| Packages with strong evidence | 121 | 122 | +1 |
| Metadata-only packages | 469 | 468 | -1 |
| fixture-behavior | 237 | 245 | +8 |
| module-load | 124 | 124 | +0 |
| source-inspection | 70 | 70 | +0 |
| source-pinned-metadata | 1083 | 1083 | +0 |
| typecheck | 27 | 29 | +2 |
| npm | 1539 | 1542 | +3 |
| pnpm | 4 | 9 | +5 |
| yarn | 4 | 6 | +2 |

`@eslint/js` gained behavior evidence. Six transitions required no migration edits; four passed with recorded repairs. The cards state the baseline and test-environment prerequisites.

| Check | Platform | Manager | Result | Browsers or support boundary |
| --- | --- | --- | --- | --- |
| [T01-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792579) | Linux x64 | yarn 1.22.22 | NO_CHANGE | node-modules |
| [T02-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792491) | Linux x64 | pnpm 10.14.0 | PASS_REPAIRED | node-modules |
| [R01-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792588) | Linux x64 | pnpm 9.15.5 | NO_CHANGE | node-modules |
| [R02-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792529) | Linux x64 | npm 11.21.3 | NO_CHANGE | node-modules |
| [V01-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792525) | Linux x64 | pnpm 10.12.1 | PASS_REPAIRED | Chromium 139.0.7258.5, Firefox 140.0.2, WebKit 26.0 |
| [V02-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792510) | Linux x64 | pnpm 10.14.0 | PASS_REPAIRED | Chromium 139.0.7258.5 |
| [E01-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792489) | Linux x64 | yarn 1.22.22 | NO_CHANGE | node-modules |
| [E02-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792547) | Linux x64 | npm 11.21.3 | NO_CHANGE | node-modules |
| [D01-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792846) | Linux x64 | pnpm 9.15.5 | NO_CHANGE | node-modules |
| [D02-linux](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792687) | Linux x64 | npm 11.21.3 | PASS_REPAIRED | node-modules |
| [R01-win32](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792603) | Windows x64 | pnpm 9.15.5 | NO_CHANGE | node-modules |
| [E01-win32](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792680) | Windows x64 | yarn 1.22.22 | NO_CHANGE | node-modules |
| [R01-darwin](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792648) | macOS arm64 | pnpm 9.15.5 | NO_CHANGE | node-modules |
| [E01-darwin](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792607) | macOS arm64 | yarn 1.22.22 | NO_CHANGE | node-modules |
| [npm-workspace](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792246) | Linux x64 | npm 11.21.3 | PASS | node-modules; project: NO_CHANGE |
| [npm-peer](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792315) | Linux x64 | npm 11.21.3 | PASS | node-modules; project: NO_CHANGE |
| [pnpm-workspace](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792239) | Linux x64 | pnpm 10.14.0 | UNSUPPORTED | PACKAGE_MANAGER_PNPM_UNSUPPORTED; project: PASS_REPAIRED |
| [pnpm-peer](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792330) | Linux x64 | pnpm 9.15.5 | UNSUPPORTED | PACKAGE_MANAGER_PNPM_UNSUPPORTED; project: NO_CHANGE |
| [yarn-classic-workspace](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792288) | Linux x64 | yarn 1.22.22 | PASS | classic-node-modules |
| [yarn-classic-peer](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792355) | Linux x64 | yarn 1.22.22 | PASS | classic-node-modules |
| [yarn-berry-workspace](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792328) | Linux x64 | yarn 4.9.2 | PASS | berry-node-modules |
| [yarn-berry-peer](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792201) | Linux x64 | yarn 4.9.2 | PASS | berry-node-modules |
| [yarn-pnp-workspace](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792282) | Linux x64 | yarn 4.9.2 | UNSUPPORTED | PACKAGE_MANAGER_YARN_BERRY_UNSUPPORTED |
| [yarn-pnp-peer](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621/job/149029792420) | Linux x64 | yarn 4.9.2 | UNSUPPORTED | PACKAGE_MANAGER_YARN_BERRY_UNSUPPORTED |

All rows use Node 24.22.3. Manager rows check selected profiles separately. The external pnpm project executed, but Core refuses authoritative Baseline for pnpm and Yarn PnP. PnP only exercised pre-install refusal. macOS 14 had no allocated runner; macOS 15 ARM64 was tested.

## Evidence levels

| Level / manager | Records | Recommendations |
| --- | ---: | ---: |
| fixture-behavior | 245 | 245 |
| module-load | 124 | 124 |
| source-inspection | 70 | 70 |
| source-pinned-metadata | 1083 | 1083 |
| typecheck | 29 | 29 |

## Package managers

| Level / manager | Records | Recommendations |
| --- | ---: | ---: |
| npm | 1542 | 1542 |
| pnpm | 9 | 9 |
| yarn | 6 | 6 |

Manager and evidence-level rows may overlap; do not sum them.

## Platforms and browsers

| Evidence | Records | Recommendations |
| --- | ---: | ---: |
| Linux | 24 | 24 |
| Windows | 7 | 7 |
| macOS | 7 | 7 |
| Chromium | 9 | 9 |
| Firefox | 3 | 3 |
| WebKit | 3 | 3 |

1527 records have no platform evidence in this map; 1542 have no browser evidence. This is unknown coverage, not incompatibility. Mobile Chromium is viewport/touch emulation. The table includes only retained runs bound to records; WebKit does not establish native Safari coverage. Physical devices are untested. Separate manager, platform and browser totals do not establish every combination; observations list the actual combinations.

## Data states

| State | Result | Revision |
| --- | --- | --- |
| prepared | VERIFIED_PREPARED_CORPUS | UNKNOWN |
| published | NOT_OBSERVED | UNKNOWN |
| local | NOT_OBSERVED | UNKNOWN |

v2 and v3 represent one corpus and are never added together. Supplied signed exports have their signatures and all shards verified; live website availability is not checked. OSV is separate from migration knowledge; inspect its freshness through the runtime diagnostic.

## Definitions and provenance

Recommendations merge only when package, kind, exact transitions, manager support, verbatim conditions, ordered actions and verification match. Conditions preserve the joint-migration cohort. Titles, summaries and sources do not replace these fields. nodeRef and relative navigation remain distinct recommendations. Exact transition match, evidence level and applicability to your project are separate dimensions.

- Identity: `recommendation-identity.v1`.
- Trusted ancestor: `0cd256261bd986fcbdd367cdee5f6ba550b77421`.
- Input set SHA-256: `69602632658b513ce6e7b28d90aa3dfde2593345468d58624d68b771bf551908`.
- v2 corpus SHA-256: `b04f397161ef1a1832a97ed715fd498d8d44d92ad4aca6da95d6fc0819f504a3`.
- v3 corpus SHA-256: `0094955b3867ab7c84d93500936d93574726f428fe9339af430799e042cd83b0`.
- Reviewed sources: 109; retained input entries: 1346.

- [Qualification run 46162323251](https://github.com/levencode-labs/deploom-npm/actions/runs/46162323251): 10 verified legs; `13ae70989bccd4db68ed1cad5df18846b903f77e5234c4f1f9ad6c72e4877fa9`.
- [Qualification run 46625713258](https://github.com/levencode-labs/deploom-npm/actions/runs/46625713258): 20 verified legs; `f5b8dd03bcc448fe408d06badb9407974d4de0384806df98d67fba3c11336f9c`.
- [Qualification run 46624388263](https://github.com/levencode-labs/deploom-npm/actions/runs/46624388263): 9 verified legs; `d52d1c771ab24cbd14782ab38a9c0c3544267044fdfc06e51baabfe3db7e6ea9`.
- [Qualification run 48510568621](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621): 24 verified legs; `2dd5ebdb75476f74c727e3f9b97502cd21e2ef1881f8b6bb36827d53f3113639`.

Record counts, CI jobs and metadata checks are not a percentage of project compatibility. retainedInputSha256 does not establish that a client has the source files, full manifest or dependency archives.

## Reproduction

```sh
python cache/coverage_map.py
python cache/coverage_map.py --check
```

Run from the repository root using dependencies and the consumer pinned by `.github/actions/setup-cache-consumer`. Generation runs no migrations or network requests. CI rejects stale JSON/Markdown. To inspect downloaded publication bytes, pass `--published-dir <export>` containing v2/v3 directories; to inspect an existing client cache, pass `--local-cache <cache-root>`. Save that separate report with `--output-dir <directory>`; publication and local state are never inferred from the prepared corpus.
