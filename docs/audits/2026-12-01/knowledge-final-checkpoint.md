# Public knowledge readback recovery

## Current checkpoint: held, not publication-accepted

PR #187 diagnostic head `40b3b9b5a7491a5a986f3160b29eeb93351f7b38` remains
held. The prepared **1,541-record** corpus has not been published or accepted.
The three retained failures establish different facts:

| Run | Observed failure | What remains unknown |
| --- | --- | --- |
| [46633001685](https://github.com/levencode-labs/deploom-npm/actions/runs/46633001685/job/142596646200) | After successful deployment, released-reader aggregate was PARTIAL: v3 UNKNOWN / KNOWLEDGE_REFRESH_FAILED; OSV/v1/v2 READY. | The original underlying transport/verifier exception was not retained. |
| [46651657387](https://github.com/levencode-labs/deploom-npm/actions/runs/46651657387/job/142657829999) | Warm v1 response was 200 with unchanged bytes but a different ETag and Last-Modified; the strict empty-304 gate failed. | Backend/replica cause of validator drift is unproven. |
| [46656467217](https://github.com/levencode-labs/deploom-npm/actions/runs/46656467217/job/142674823691) | The one new diagnostic source received HTTP 503 on the first cold v1 request, before the warm phase. | Cause of that serving failure, and the previous warm-validator discrepancy. |

Offline reconstruction of the already deployed revision **90 / 1,532 records**
with the actual candidate runtime succeeded. It proves local artifact assembly
and production cache verification only: `scope: LOCAL_MATERIALIZATION`,
`livePublication: NOT_CHECKED`. It is not a successful live public readback,
does not resolve any retained failure, and does not admit the prepared corpus.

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

Sixteen local observer controls cover unchanged requests and bytes, HTTP failure,
304, timeout, read failure, swallowed verifier rejection, bounded/redacted
output, interrupted execution, retention of an earlier attempt, failures
inside the diagnostic classifiers and sink, and final-write failure. An owned
child exits abruptly without Python cleanup and verifies that the sixteenth
response checkpoint remains complete JSON without a successful report. Eight
public-cache probe tests enforce the unchanged empty-304 gate and diagnostic
non-interference, including backend-header observations on HTTP 200 and 304. An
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

## Separate Windows warm-cache failure on the diagnostic source

The [Windows candidate job 142657829999](https://github.com/levencode-labs/deploom-npm/actions/runs/46651657387/job/142657829999)
for PR #187 head `33e9262efde71a1d4aace6fc60439aed8a78c495` failed its existing
strict warm-cache gate at 13:09:59 UTC. The actual PR merge-test source was
`97e4c5b061183e8bbf0439591d0a0570aadff9aa`; the retained receipt identifies
MCP 0.2.34 and embedded Python 3.13.17. Archive assembly, all four launcher
ownership cases, clean offline installation, three MCP client routes, and
activation/recovery/rollback had already passed. This failure is separate
from the earlier aggregate v3 refresh failure.

The [retained diagnostic artifact 15490976968](https://github.com/levencode-labs/deploom-npm/actions/runs/46651657387/artifacts/15490976968)
has ZIP SHA-256
`2f1811f2548e770c4e9f33d7f5cce376026137dc6adb23b5636b97f25f632355`.
It remains `status: failed`, `strictEmpty304WarmGate: true`, and
`automaticGateRetry: false`. OSV's warm pointer request returned 304 with zero
bytes. The v1 knowledge request returned 200 with the same 765 bytes as the
cold request:

| Observation | Cold | Warm |
| --- | --- | --- |
| Body SHA-256 | `4e32cad0c9633f2fdc626a6a51a2841593ba6eb8850e76eb75dea5b4446d79fc` | Same |
| ETag SHA-256 prefix | `182787444edf3c9e` | `05e6c25407b7ef30` |
| Last-Modified, UTC | 2026-12-01 11:13:10 | 2026-12-01 11:13:11 |
| Content-Length | 765 | 765 |
| Vary | Accept-Encoding | Accept-Encoding |

The warm request carried the cold ETag prefix. Its full body caused the
production reader to fetch the signature again. The receipt classifies these
responses as `UNCHANGED_BYTES_NEW_ETAG` and `UNCHANGED_BYTES_FULL_RESPONSE`;
neither classification authorizes a pass. The gate still requires exactly the
two original conditional requests, both returning no body.

Read-only inspection of the [Pages deployment history](https://api.github.com/repos/levencode-labs/deploom-npm/deployments?environment=github-pages&per_page=30)
found one current deployment, `8193850422`, for source `b5f23522` at 11:13.
Its [status history](https://api.github.com/repos/levencode-labs/deploom-npm/deployments/8193850422/statuses)
records success at 11:13:16. The previous deployment, `8187092595`, was from
05:23 and became inactive at 11:13:18. The [deployment job](https://github.com/levencode-labs/deploom-npm/actions/runs/46633001685/job/142596508168)
selected one `github-pages` artifact, `15479539696`; its verified ZIP SHA-256 is
`acbe5f0649003dd2c089589959f7a3a1dc14d2fb7e5e3c60f9f23e01b647c756`.
The actual tar entries for v1 cache, signature, OSV pointer, and both modern
indices all have mtime **11:11:40**, distinct from both HTTP Last-Modified
values. A publisher timestamp change therefore has no demonstrated corrective
mechanism in these observations.

The probe and production transport use the same fixed `/v1/cache.json` URL in
both requests and add only `If-None-Match` on the second. The
[pinned Python 3.13.17 transport](https://github.com/python/cpython/blob/v3.13.17/Lib/http/client.py)
adds `Accept-Encoding: identity` automatically when no explicit encoding header
was declared. This source inspection is not a wire capture: the failed receipt
did not retain the actual request headers or backend-identifying response
headers. Different serving replicas or backend metadata remain an **unproven
hypothesis**. The available evidence does not establish a deterministic
publisher fix, a content-negotiation change, or a concurrent publication.

The next diagnostic source adds only SHA-256 fingerprints of response
`X-Served-By`, `Via`, `Server`, and `X-GitHub-Request-Id`, including 304 error
responses. Input is bounded to 512 characters and truncation is explicit; raw
values are never retained. It also fingerprints `If-None-Match` actually
declared on the Request object. `Accept-Encoding` is recorded only if present
on that object, with safe fixed value labels. `scope: REQUEST_OBJECT_ONLY`
expressly excludes automatic headers added later by the HTTP implementation.
The installed request, bytes, original exception and request count remain
unchanged even if classification or its diagnostic sink fails.

This missing observation justified one new-source diagnostic run. The failed
run was retained without retrying it, weakening the gate, or claiming the
serving cause was fixed. The resulting failure below remains a
publication/admission blocker.

## New-source HTTP 503: terminal observation for this task

The [next Windows candidate job](https://github.com/levencode-labs/deploom-npm/actions/runs/46656467217/job/142674823691)
passed its archive, launcher, clean container install, client smoke and
activation/recovery/rollback stages. At **13:37:44 UTC**, profile `one` received
HTTP **503** for its initial cold `/v1/cache.json` request after successfully
reading OSV. The installed v1 reader retained its ordinary rejection/fallback
behavior, and the probe failed with `Public example record unavailable`.
No warm phase ran; this result cannot compare warm response validators or
confirm a cause for the preceding ETag discrepancy.

The [exact retained receipt](windows-public-cache-receipt-46656467217.json)
comes from [artifact 15493860812](https://github.com/levencode-labs/deploom-npm/actions/runs/46656467217/artifacts/15493860812),
whose verified ZIP SHA-256 is
`f3b8a61314f87fbf59d22b16aa12c595f2e47e2520182d79ddab4ec7fb9cdef7`.
The receipt identifies source `3943f4311d75c00f8a722065fd7ab2a3cee92825`
(the PR merge-test source), MCP 0.2.34, and embedded Python 3.13.17.
Its probe SHA-256 `ebb3aed3f4c8cfc218c86f0ce32e49904eb576f7fb0d98e7238922765370adf6`
matches the Windows CRLF representation of the reviewed diagnostic source.

The 503 response declared 54,887 bytes and `X-Cache: MISS`; ETag,
Last-Modified and X-GitHub-Request-Id were absent. `Server` and `X-Served-By`
fingerprints differ from the preceding OSV 200 response, while `Via` matches.
Only fingerprints are retained. The request observation is explicitly
`REQUEST_OBJECT_ONLY`; no automatic Accept-Encoding wire header is claimed.
The error body was not read or retained. This is a concrete HTTP availability
failure, not proof of a defect in the signed corpus or a publisher timestamp
fix. No additional gate run or full-corpus replay followed this observation.

The duplicate push-side [records-admission job](https://github.com/levencode-labs/deploom-npm/actions/runs/46656458288/job/142674144154)
also failed its existing ancestry requirement because current main
`44417a522109f299f8f705c31417e6e6300439f3` was not an ancestor of branch
head `40b3b9b5a7491a5a986f3160b29eeb93351f7b38`. The PR synthetic merge's
records-admission passed. This is a separate branch-integration requirement;
it must be resolved by incorporating main, never by relaxing the trust gate.

## Next knowledge task: resume only with a concrete corrective basis

Retain this held checkpoint until a serving correction or a specifically
justified new diagnostic task supplies a concrete next action. Do not retry
the retained runs to seek a green result. Start from a clean dedicated checkout,
preserve the existing evidence commits, and synchronize the PR with current main:

```sh
git fetch origin main
gh pr checkout 187 --repo levencode-labs/deploom-npm
git merge --no-ff --no-edit origin/main
git merge-base --is-ancestor origin/main HEAD
python -B -m unittest discover -s ci -p test_public_data_observations.py -v
python -B -m unittest discover -s ci -p test_public_cache_probe.py -v
```

Resolve any conflict without changing native receipt identities, source
provenance, signature verification, full-corpus parity, freshness, manager
negative controls, or the two-profile empty-304 gate. After the justified
corrective change is reviewed and published, record the exact branch head and
inspect its new-source checks:

```sh
KNOWLEDGE_HEAD=$(git rev-parse HEAD)
gh pr view 187 --repo levencode-labs/deploom-npm --json headRefOid,statusCheckRollup
gh pr checks 187 --repo levencode-labs/deploom-npm --watch --fail-fast
```

Require the reviewed head to match `KNOWLEDGE_HEAD`. Both applicable ancestry
checks and all existing source/installed gates must pass; a green synthetic
merge does not erase the branch ancestry failure. Preserve every failed
receipt. A further external failure keeps the PR held, with no automatic
retry, narrower matrix, alternate publisher, guessed timeout, or header trick.

Only after that acceptance may the reviewed PR be merged. The normal
`cache-pages.yml` push workflow performs publication; do not dispatch an old
run. Capture the merge commit and its actual publication run:

```sh
KNOWLEDGE_MAIN=$(gh pr view 187 --repo levencode-labs/deploom-npm --json mergeCommit --jq '.mergeCommit.oid')
test -n "$KNOWLEDGE_MAIN" && test "$KNOWLEDGE_MAIN" != null
KNOWLEDGE_RUN=$(gh run list --repo levencode-labs/deploom-npm --workflow cache-pages.yml --event push --commit "$KNOWLEDGE_MAIN" --limit 1 --json databaseId --jq '.[0].databaseId')
test -n "$KNOWLEDGE_RUN" && test "$KNOWLEDGE_RUN" != null
gh run view "$KNOWLEDGE_RUN" --repo levencode-labs/deploom-npm --json headSha,status,conclusion,jobs
gh run download "$KNOWLEDGE_RUN" --repo levencode-labs/deploom-npm --name installed-candidate-acceptance --dir "knowledge-evidence-$KNOWLEDGE_RUN/candidate"
gh run download "$KNOWLEDGE_RUN" --repo levencode-labs/deploom-npm --name installed-public-data-verification --dir "knowledge-evidence-$KNOWLEDGE_RUN/readback"
gh run download "$KNOWLEDGE_RUN" --repo levencode-labs/deploom-npm --name signed-candidate --dir "knowledge-evidence-$KNOWLEDGE_RUN/pages"
```

Wait for the identified run to finish before accepting its output. Its
prepare/sign/installed-candidate/deploy/verify-installed jobs must all succeed.
Both released-runtime and fresh installed-reader readbacks must preserve
complete **1,541-record parity**, the exact deployment revision, and all four
aggregate sources READY. The modern editions must be FRESH and match the
approved candidate's raw index, signed freshness and signature hashes, not
merely the same validity window. OSV must be a real fresh manifest-bound
database. Diagnostics alone, a `running` checkpoint, successful deployment,
or local materialization are insufficient acceptance.

Finally, feed those exact signed Pages bytes and original OSV release assets
to the accepted portable runtime's `materialize_runtime_cache.py`, using the
new readback's v3 index SHA/revision and `--expected-records 1541`. Require its
production runtime and all four local sources READY, FRESH v2/v3, and all six
frozen batch queries bound to that exact v3 index. Update the downstream
runtime/cache binding and repeat its existing offline acceptance gates. Until
this publication and rebinding succeed, downstream preparation may use the
explicitly frozen old revision 90 / 1,532-record corpus, with that limitation
preserved in its receipts and task assignment.
