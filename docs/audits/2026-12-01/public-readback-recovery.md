# Public knowledge readback recovery

## Retained failure and what it establishes

[Publication run 46633001685](https://github.com/levencode-labs/deploom-npm/actions/runs/46633001685)
used npm source `b5f23522e5f1ee2283fb16f7d4eec479638f5b8e`.
Preparation, signing, installed candidate verification and the Pages deployment
succeeded. The subsequent
[installed readback job 142596646200](https://github.com/levencode-labs/deploom-npm/actions/runs/46633001685/job/142596646200)
failed: the aggregate status was `PARTIAL`, with OSV, knowledge v1 and v2
`READY`, and knowledge v3 `UNKNOWN / KNOWLEDGE_REFRESH_FAILED`.

The job installed the released MCP 0.2.34 wheel with SHA-256
`38bf385854cedb97734d5f86d38803d2bba49ce106a1e36d3bded2b89cabc5ad`.
Its source is `0c990137e3b713f944cd7a053f04d0e8470af337` and its bundled
Core source is `8c65fc7311062169d1b1e058c5463a39efaed3d9`.
That reader intentionally catches transport and verification errors inside
`shared_records_v2._refresh` and returns `False`. The aggregate cannot recover
the discarded exception. The original CI upload step was skipped after the
failed readback, so no complete installed readback receipt was retained.

The original log does not establish a CDN, timeout, signature, corpus or other
root cause. A later successful observation does not assign that cause or erase
the failed attempt. Candidate compatibility before deployment and a successful
deployment are separate facts from a successful live readback.

## Correction

The readback tools now observe the installed transport and its existing signed
verifiers. They retain a separate bounded diagnostic receipt on success,
exception or Python interruption. It records the exact public route, response
status, safe bounded headers, byte digest, timeout/error type, signed index
identity, and any caught verifier rejection. Arbitrary exception text, query
strings, signed redirect URLs, authorization headers and response bodies are
not copied into the receipt.

Observation makes no additional request and does not change request arguments,
redirect policy, timeouts, retries, return values, raised errors or verifier
results. A failure in a diagnostic classifier or in-memory sink is counted
without replacing the original operation's result or exception. Aggregate
observations admit only fixed public status/reason fields and an OSV tag;
arbitrary future status payloads are not copied. The original signature, digest, full-corpus equality, exact revision,
signed lifetime and aggregate `READY` gates remain unchanged. A failure still
fails the job and never writes a successful acceptance report. Existing output
paths are refused so a new invocation cannot overwrite a preceding attempt.

The deploy and scheduled readback jobs upload their diagnostic receipts even
after a failed step, with 90-day retention. Their original missing-artifact
error policy is retained. The successful acceptance JSON remains a separate
file; the presence of diagnostics alone is not acceptance.

Initial and periodic receipts are written atomically, after each group of
sixteen observed responses and immediately after an observed failure. A forced
process exit that cannot execute Python cleanup leaves a complete `running`
checkpoint: this means **INCOMPLETE**, never accepted. An observer/checkpoint
failure cannot replace the original transport or verifier result. A final
diagnostic write failure preserves an existing readback exception; following
a successful operation it fails the gate before creating its acceptance file.

## Bounded local reproduction

One cold local attempt installed the exact published wheel and observed its
ordinary refresh calls, without retries. At its 20-minute budget it was stopped
with exit code 130. The forceful stop did not execute Python `finally`, so only
stdout progress and the committed cache survived; a complete transport trace
is not claimed. This directly motivated the atomic running checkpoints above.

The retained [local observation](local-readback-observation.json) is explicitly
`INCOMPLETE / TIME_LIMIT`, not release or publication acceptance. Offline
verification of its committed cache confirmed the valid public v3 revision 90,
all 240 shards and 1,532 distinct records. Its signed index SHA-256 is
`24d5f8af19c55fe37bb6c49a4649a344ad96adba9bf78ec4a1d2fc89795b7a4d` and source
SHA-256 is `14002b40ba0f4670f3db243a96fda71f7c330fbb0be8c5ba65e931d4dc484db8`.
The OSV database was also committed and verified; v2 and the aggregate live
readback were incomplete. The historical v3 failure did not recur before this
time limit. Its original root cause remains unclassified. No further local
live replay was made; CI must supply the complete fresh readback.

## Validation and admission boundary

Fifteen local observer controls cover unchanged requests and bytes, HTTP failure,
304, timeout, read failure, swallowed verifier rejection, bounded/redacted
output, interrupted execution, retention of an earlier attempt, failures
inside the diagnostic classifiers and sink, and final-write failure. An owned
child exits abruptly without Python cleanup and verifies that the sixteenth
response checkpoint remains complete JSON without a successful report. Six existing
public-cache probe tests still enforce the unchanged empty-304 gate. An
additional test using the actual installed released MCP 0.2.34 proves that an
invalid v3 signature is observed, still returns `False`, requests no shards and
activates no SQLite edition.

The prepared knowledge admission at
`1c3ab033649e2ebecff6dce62802dbe6d7e74d36` remains a separate change:
1,541 records and the selected 30/30 exact major boundaries. Its retained
native reports, exact artifact bytes and historical/current reader cohorts
were reviewed; the eight report-verifier and three cohort regressions pass.
That source review does not itself publish the new corpus or accept a runtime
release. Publication must retain a fresh successful readback of its own exact
revision and bytes after merging the reviewed admission.
