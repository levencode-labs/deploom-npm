# Nine native consumer contracts

This bundle retains the original nine GitHub Actions artifact ZIPs and their
extracted execution reports from [run 46624388263](https://github.com/levencode-labs/deploom-npm/actions/runs/46624388263).
The later platform-only follow-up retains the same nine-contract fixture, installer
and workflow bytes; these reports retain their actual executed source identity.
Every job passed on the exact source commit
`a8da8a6a9305329b1086d8de3eb5354e1f8c72a4`. The ZIP SHA-256 values match the
GitHub artifact API digests. The retained API observation identifies the source,
workflow, successful jobs and artifact IDs; it is reviewable provenance, not a
cryptographic GitHub attestation.

Recomputed acceptance SHA-256:
`d52d1c771ab24cbd14782ab38a9c0c3544267044fdfc06e51baabfe3db7e6ea9`.
The accepted source is an ancestor of trusted main
`b5f23522e5f1ee2283fb16f7d4eec479638f5b8e`. `SHA256SUMS` inventories every
retained file in this bundle except the checksum file itself.

| Consumer contract | Exact transition | Behavior checked |
| --- | --- | --- |
| DOM Testing Library peer | @testing-library/react 15.0.7 → 16.3.3 | Render, query, click, state and cleanup with the same peer omission policy |
| Explicit Babel integration | @vitejs/plugin-react 5.1.2 → 6.0.1 | Transformed React output and interaction in development and production |
| Vue application API | vue 2.7.16 → 3.5.45 | Mount, event mutation and unmount in Chromium |
| Angular module API | @angular/core 21.2.17 → 22.2.3 | Real CLI AOT production build, injected provider and browser interaction |
| Generated translation key | react-i18next 16.5.8 → 17.0.13 | Initialized locale lookup, interpolation and rendered markup |
| Browser polyfill and assets | webpack 4.38.0 → 5.106.2 | Production build, browser path result and fetched asset bytes |
| Babel pipeline | @babel/core 7.0.0 → 8.0.0 | Actual syntax and consumer transforms, followed by emitted-code execution |
| DOM assertions | @testing-library/jest-dom 5.17.0 → 6.1.5 | Actual Jest/jsdom matcher assertions and failing poisoned content |
| Compiler consumers | typescript 6.0.2 → 7.0.2 | Clean emission, Node execution, browser bundle, runtime alias and stale-output controls |

All jobs use Linux x64, Node 24.18.0 and npm 11.16.0. Five contracts launch
Playwright 1.56.1 Chromium headless shell 141.0.7390.37. The installed browser
binary SHA-256 is
`6c82af1bb96955970f0ff50884bcbd75f200222414dc136076ada667bf4628d1`
in all five reports. Each report binds the complete tracked fixture input set,
exact dependency profiles and lock files to the source commit.

`ci/precodex_knowledge_receipts.py` recomputes `acceptance.json` from Git inputs
and all nine original reports. `cache/coverage_map.py` additionally checks the
retained ZIP bytes, API observations, job identities and artifact mappings before
binding any platform or browser claim to a record's exact evidence source and
transition. A successful workflow alone cannot attach coverage to another record.

The baseline, held failure, repaired consumer and independent controls are all
required. Failed criteria were not changed into passing results. The preceding
source-scan finding and its narrowly scoped installer correction are documented
in `docs/audits/2026-12-01/pre-codex-knowledge-source-review.md`.

These are minimal reproducible consumers. They do not prove complete upstream
project migrations, package archive retention, other platforms, native Safari,
physical devices or Codex acceptance. Existing weaker records keep their
original evidence level; the behavior evidence belongs to separately reviewed
records. The detailed applicability conditions, replay flags and negative
controls remain in the source fixtures and each knowledge record.
