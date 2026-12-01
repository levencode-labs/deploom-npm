# DepLoom knowledge coverage

Generated from verified inputs. [JSON](coverage-map.json).

The prepared corpus does not establish publication or installation in a local client. Guidance remains ADVISORY_ONLY; recipient-project verification is required.

| Metric | Count |
| --- | ---: |
| Records | 1541 |
| Distinct recommendations | 1541 |
| Merged records | 0 |
| Packages | 697 |
| Exact transitions | 1527 |

## Evidence levels

| Level / manager | Records | Recommendations |
| --- | ---: | ---: |
| fixture-behavior | 237 | 237 |
| module-load | 124 | 124 |
| source-inspection | 70 | 70 |
| source-pinned-metadata | 1083 | 1083 |
| typecheck | 27 | 27 |

## Package managers

| Level / manager | Records | Recommendations |
| --- | ---: | ---: |
| npm | 1539 | 1539 |
| pnpm | 4 | 4 |
| yarn | 4 | 4 |

Manager and evidence-level rows may overlap; do not sum them.

## Platforms and browsers

| Evidence | Records | Recommendations |
| --- | ---: | ---: |
| Linux | 14 | 14 |
| Windows | 5 | 5 |
| macOS | 5 | 5 |
| Chromium | 7 | 7 |
| Firefox | 2 | 2 |
| WebKit | 2 | 2 |

1527 records have no platform evidence in this map; 1534 have no browser evidence. This is unknown coverage, not incompatibility. Mobile Chromium is viewport/touch emulation. The table includes only retained runs bound to records; WebKit does not establish native Safari coverage. Physical devices are untested. Separate manager, platform and browser totals do not establish every combination; observations list the actual combinations.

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
- Trusted ancestor: `b5f23522e5f1ee2283fb16f7d4eec479638f5b8e`.
- Input set SHA-256: `4cbdfce21e4b069b74a4995eef938c241906af7209d337f047aa43db47360709`.
- v2 corpus SHA-256: `eadfeba85f8629aa99f3adcf600739120ff352f3117d55d8a4ae5d6a40bc36f6`.
- v3 corpus SHA-256: `5276f93656ecdabe801859b3792dca60864f0fc84c770f31931a77be061179ad`.
- Reviewed sources: 108; retained input entries: 1173.

- [Qualification run 46162323251](https://github.com/levencode-labs/deploom-npm/actions/runs/46162323251): 10 verified legs; `13ae70989bccd4db68ed1cad5df18846b903f77e5234c4f1f9ad6c72e4877fa9`.
- [Qualification run 46625713258](https://github.com/levencode-labs/deploom-npm/actions/runs/46625713258): 20 verified legs; `f5b8dd03bcc448fe408d06badb9407974d4de0384806df98d67fba3c11336f9c`.
- [Qualification run 46624388263](https://github.com/levencode-labs/deploom-npm/actions/runs/46624388263): 9 verified legs; `d52d1c771ab24cbd14782ab38a9c0c3544267044fdfc06e51baabfe3db7e6ea9`.

Record counts, CI jobs and metadata checks are not a percentage of project compatibility. retainedInputSha256 does not establish that a client has the source files, full manifest or dependency archives.

## Reproduction

```sh
python cache/coverage_map.py
python cache/coverage_map.py --check
```

Run from the repository root using dependencies and the consumer pinned by `.github/actions/setup-cache-consumer`. Generation runs no migrations or network requests. CI rejects stale JSON/Markdown. To inspect downloaded publication bytes, pass `--published-dir <export>` containing v2/v3 directories; to inspect an existing client cache, pass `--local-cache <cache-root>`. Save that separate report with `--output-dir <directory>`; publication and local state are never inferred from the prepared corpus.
