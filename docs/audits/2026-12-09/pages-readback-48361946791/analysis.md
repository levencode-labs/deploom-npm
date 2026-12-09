# Original npm Pages readback failure — 9 December 2026

## Finding

Run [48361946791](https://github.com/levencode-labs/deploom-npm/actions/runs/48361946791),
attempt 1, source `1265db33793a34f955787e337ed9f0cd28053721`, is retained as
**failed**. Pages deployment succeeded; its subsequent released-runtime
readback failed.

The exact observed cause is **HTTP 503 while opening one v2 knowledge shard**:

`/deploom-npm/v2/shards/5e/8f11eb5ec03635e0d1d06b5a2843b2f5279e9abb53530f0522f148b8baa1fdc7.json`

The request began at **17:40:35.382 UTC**. The response headers arrived after
37.205 ms. The recorded stage is `open`, with no payload bytes or payload
digest recorded. Headers include `X-Cache: MISS`, `X-Cache-Hits: 0`,
`Content-Length: 54887`, and no ETag. The final host is the expected public
GitHub Pages host. These observations identify the failed HTTP delivery; they
do not establish which server, CDN, intermediary or operational event caused it.

The failed diagnostics contain **one transport error, zero verifier failures,
zero dropped observations and zero diagnostic errors**. They report the
aggregate as `PARTIAL`: OSV, knowledge v1 and v3 are `READY`; knowledge v2 is
`UNKNOWN / KNOWLEDGE_REFRESH_FAILED`.

## Why the released reader reports UNKNOWN

The saved published MCP 0.2.34 wheel has SHA-256
`38bf385854cedb97734d5f86d38803d2bba49ce106a1e36d3bded2b89cabc5ad`.
The failed run's three recorded module hashes match its `public_cache.py`,
`shared_records.py`, and `shared_records_v2.py` exactly.

The released `shared_records_v2._refresh` reads each shard before passing its
payload to `verified_shard`. An HTTP error interrupts that read and is caught
by its existing `OSError`/`HTTPException` handling, returning `False`.
The incomplete edition is not committed as a complete trusted v2 cache.
The unchanged aggregate gate requires every source to be `READY`, so the
observed `PARTIAL` correctly fails the job. No weaker verifier or retry was
introduced during this investigation.

Both the v2 and v3 index were already verified as revision **97**, with
**1,541 records** each. The failed run contains no signature/schema rejection
for this event.

## Timeline and the separate successful reader

All times below are UTC on 9 December 2026.

| Event | Time |
| --- | --- |
| Pages deployment created | 17:39:56.793 |
| Pages deployment reported success | 17:40:01.149 |
| Released reader started | 17:40:18.956 |
| Released reader opened the shard and received 503 | 17:40:35.382 |
| Released reader completed with failure | 17:40:35.490 |
| Independent current data reader started | 17:40:45.090 |
| That reader opened the same shard and received 200 | 17:40:51.323 |
| Independent data reader completed successfully | 17:40:54.314 |

The later request was **15.941 seconds** after the failed request. It received
**3,869 bytes** whose SHA-256 is exactly the digest in the shard filename:
`8f11eb5ec03635e0d1d06b5a2843b2f5279e9abb53530f0522f148b8baa1fdc7`.
The v2/v3 index and signature bytes also match between both readers. The
successful reader checked revision 97, all reviewed rows and signed freshness.

That later success does not replace the original released-reader failure.
It is an independent, explicitly data-only gate using a different exact wheel:

| Identity | Failed released reader | Successful independent data reader |
| --- | --- | --- |
| MCP version | 0.2.34 | 0.2.35 |
| MCP commit | `0c990137e3b713f944cd7a053f04d0e8470af337` | `0ff43ef1fcf4fdd050c75139c83bb3d633842dc2` |
| Core commit | `8c65fc7311062169d1b1e058c5463a39efaed3d9` | `725cce877300630f1ebf1d4fb4402bbc1687c168` |
| Wheel SHA-256 | `38bf385854cedb97734d5f86d38803d2bba49ce106a1e36d3bded2b89cabc5ad` | `275cabb262e9192043f517f5c45cb2f66a0b168d400583d0a2a887a7e3c1810f` |
| Python | 3.13.18 | 3.13.18 |
| Scope | Published runtime readback | `KNOWLEDGE_DATA_GATE_ONLY`; `runtimeReleaseAccepted=false` |

The successful reader is from the retained data-gate CI artifact/run, not the
new MCP PR86 runtime. Its success cannot establish complete release acceptance
or prove that a later execution of the old wheel would pass.

The separate Windows conditional-request observation occurred around
17:39:03–17:39:05 UTC, before the recorded Pages deployment creation. This
investigation establishes no shared cause between that event and this 503.

## Minimal repeat scope, reviewed but not executed here

The exact [workflow at the failed run's source commit](https://github.com/levencode-labs/deploom-npm/blob/1265db33793a34f955787e337ed9f0cd28053721/.github/workflows/cache-pages.yml)
has the chain `prepare → sign → verify-candidate → deploy → verify-installed`.
The failed `verify-installed` job **148519403921** is separate from the
successful deploy job **148519252982**. It has `needs: deploy` and no downstream
jobs. Its steps install/read the locked readers, consume the existing
`installed-candidate-acceptance` artifact, read public data, and upload
diagnostics. They do not build, sign or deploy public data.

[GitHub's rerun contract](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)
preserves the original commit/ref and repeats the selected job and its
dependents; unaffected prerequisite jobs retain their outputs. Thus a repeat
of that specific readback job would not mint or publish a replacement edition.
Its strict expected revision would remain **97**. A whole-workflow repeat would
run `prepare` again, including a new `issued_at`, signing and deployment, so
it has a materially different scope.

The readback's [composite data-reader setup](https://github.com/levencode-labs/deploom-npm/blob/1265db33793a34f955787e337ed9f0cd28053721/.github/actions/setup-knowledge-reader/action.yml)
downloads the already-pinned artifact **15336900967** and exact wheel digest;
it does not rebuild the MCP reader. Any later attempt and artifact must be
recorded separately from this original failure. No repeat was executed by
this investigation.

The pinned upload action defaults to `overwrite: false` and invokes deletion
only when overwrite is enabled. This review does not promise that GitHub
will preserve earlier-attempt artifact URLs or that every retry will avoid
an artifact-name conflict. Original evidence is therefore retained here by
exact bytes and digest; no artifact was deleted or overwritten.

## Evidence preservation and remaining blocker

Original run/job/artifact metadata, deployment/readback logs and artifact ZIP
were copied from the npm audit agent's existing downloads, without modifying
those originals or downloading the artifact again. The artifact is
`installed-public-data-verification`, ID **16313557292**, **157,590 bytes**,
SHA-256 `83da1330fbd3c7e321da609614260d0b8c2fc6b345fea3b1efa45c23c99726f7`.
Its size and digest match the retained GitHub artifact metadata.

The original readback log is retained as lossless gzip; its decoded byte count
and SHA-256 are in the receipt. This preserves original trailing whitespace
without introducing whitespace errors into a text diff. The raw original
remains unchanged in the audit workspace.

See [the original-file receipt](original-artifact-receipt.json) for hashes,
[the analysis receipt](analysis.json) for identities and observations, and
[the shard comparison](failed-shard-comparison.json) for both exact response
observations. The [runtime module receipt](released-runtime-module-identity.json)
binds the failed reader to its published wheel.

No additional public-service probe, runtime code change or new publication
was performed by this investigation. The original complete released-runtime
readback remains an unsatisfied gate. The evidence supports a specific
HTTP-delivery failure with later successful delivery of the same content;
it does not support a signature-format regression or a proven infrastructure
root cause.
