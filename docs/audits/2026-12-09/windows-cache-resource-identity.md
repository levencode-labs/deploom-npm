# Windows cache diagnostics: compare the same resource — 2026-12-09

This follow-up is based on npm main
`1265db33793a34f955787e337ed9f0cd28053721`. It corrects a confirmed diagnostic
classification error. **It does not fix or reclassify the observed HTTP ETag
change, and the original Windows run remains a failure.** No job was rerun
during this investigation.

## Original failure and unchanged inputs

[Windows main run 48361946476](https://github.com/levencode-labs/deploom-npm/actions/runs/48361946476)
failed in candidate job `148510986705`, step 18, **Verify anonymous public cache
from two installed profiles**. `ci/probe_public_cache.py` raised
`ValueError: Strict warm-cache gate failed; inspect retained transport and byte identities.`
Build/archive inspection, launcher ownership, clean-container offline setup,
the client smoke tests and interrupted activation/recovery checks had passed.
The probe stopped in profile `one`; profile `two` was not reached.

The original structured receipt and traceback are retained without rewriting:
[main receipt](windows-cache-resource-identity/main-original-receipt.json),
[traceback](windows-cache-resource-identity/main-original-traceback.log).
The diagnostic artifact was `16312463279`, **2,779 bytes**, SHA-256
`e097033562ce971e21fe02b7cf4bc9c84221cb4e2e17ebe1bc9943469a7fdac3`;
its downloaded ZIP matched GitHub's digest and size before reading its receipt.

[PR run 48359556265](https://github.com/levencode-labs/deploom-npm/actions/runs/48359556265)
had passed with [its retained original receipt](windows-cache-resource-identity/pr-original-receipt.json).
The API head was `b5b875fa3c4e5aba4b4bb4863e1c8224d4daf23e`; the checkout/probe
source was the PR synthetic merge `ec1a472371f07494d54b65823530b5f1dd37b184`.
Both runs used installed Python **3.13.17**, MCP **0.2.34**, MCP source
`0c990137e3b713f944cd7a053f04d0e8470af337`, and Core
`8c65fc7311062169d1b1e058c5463a39efaed3d9`. Their probe, `public_cache.py`
and `shared_records.py` byte hashes are identical. These were development
wheels built from the same pinned source; no equality claim is made for the
entire independently assembled npm archives, which this development workflow
did not retain as release artifacts. The failing probe does not call the
published-runtime guard.

## HTTP observation remains UNCLASSIFIED

All timestamps below are UTC on 2026-12-09 (Asia/Yekaterinburg is UTC+05:00).

| Observation | Cold pointer | Warm pointer |
| --- | --- | --- |
| Request started | 17:39:03.264 | 17:39:04.781 |
| HTTP status / bytes | 200 / 269 | 200 / 269 |
| Returned ETag SHA-256 prefix | `1d2a63dba1cf4660` | `4bbea043adf7322a` |
| Last-Modified | 17:16:14 | 17:16:15 |
| X-Cache / Age | MISS / 0 | MISS / 0 |

Both bodies have SHA-256
`0c7753f26a643a331e0c8887712fd38f9ea139ba83b0984f608251b6d7845f6e`.
The warm Request object's `If-None-Match` fingerprint matches the cold ETag.
The source GET URL is the same OSV pointer in the identical installed code.
Neither Request object explicitly declared `Accept-Encoding`; the receipt
does **not** capture its actual wire value or changes by intermediaries.
Do not treat the absence of an explicitly declared field as observed wire
equality. `osvEditionChanged` was false, `recordsReady` true, and the warm
knowledge index returned 304 with zero bytes.

The previous Pages deployment for main `f28178cc…` reported success at
**17:16:18.766**. The next Pages run, `48361946791` at `1265db3…`, started its
deploy step at **17:39:55**, created the deployment at **17:39:56.793** and
reported success at **17:40:01.149**. Therefore that new deployment did **not**
occur between the Windows cold/warm requests; it started after the failure.
The cause of the validator difference remains **UNCLASSIFIED**, not a proven
rollout race, product regression or infrastructure incident.

[RFC 9110 §8.8.1](https://www.rfc-editor.org/rfc/rfc9110.html#section-8.8.1)
permits strong validators to change without representation data changing.
Identical body hashes alone therefore do not establish an HTTP violation or
the reason for a changed validator. This does not relax the project's stricter
empty-304 warm-cache gate.

The later Pages released-reader failure is investigated separately in
[its own appendix](pages-readback-48361946791/analysis.md). It is not evidence
that the earlier Windows failure was caused by the new deployment.

## Confirmed diagnostic defect and narrow fix

The original `classify_warm` indexed cold responses only by the broad `route`
label. Both the OSV release manifest (**424 bytes**) and database blob
(**7,416,814 bytes**) use `osv-release`. The later blob overwrote the manifest's
entry. The warm manifest was then compared against that blob and falsely
labelled `CHANGED_BYTES`. Its actual cold/warm manifest bodies have the same
SHA-256 `801d4208d06c474573966ab6064813dbfeed4002a07335d043d760fe2d764945`.

`ci/probe_public_cache.py` now records **`requestUrlSha256`**, the SHA-256 of
the complete **source GET URL argument before redirects**. It is not an
observed wire URL. Raw URLs and redirected/signed `Location` values are not
retained. Cold/warm classification requires the same valid fingerprint and
includes it in the comparison so the source records can be identified.
Existing route labels and `cause: UNCLASSIFIED` are preserved. Old or malformed
receipts without usable identity return `NO_COMPARABLE_COLD_BODY`; there is
no fallback to comparison by the broad route.

This changes diagnostics only. Requests, conditional headers, redirect rules,
timeouts, retries, byte-count acceptance and the strict 304 gate are unchanged.
An identical-body 200 still fails the original gate. No source runtime,
published-runtime guard, stable wheel lock, package version or candidate pin
is changed by this patch.

## Before/after verification

| Check | Result |
| --- | --- |
| Manifest + blob sharing `osv-release`, then unchanged warm manifest, against the old classifier | **FAIL**: actual `CHANGED_BYTES`, expected `UNCHANGED_BYTES_FULL_RESPONSE`; [original baseline log](windows-cache-resource-identity/resource-collision-before.log) |
| Focused probe diagnostics suite after the fix | **12 PASS**; [log](windows-cache-resource-identity/probe-tests-after.log) |
| Complete source `ci/test_*.py` suite | **82 PASS**; [log](windows-cache-resource-identity/ci-unit-tests-after.log) |

Regressions also preserve detection of changed bytes for the same resource,
reject comparison with another/missing resource identity, confirm that raw
URL/query secrets are absent, keep exact empty-304 acceptance and keep rejection
of unchanged-body full responses. No live CI result is inferred from these
source unit tests.

Commands: from `ci/`, run
`../build/audit-venv/bin/python -m unittest -v test_public_cache_probe`;
from repository root, run
`env -u PYTHONPATH build/audit-venv/bin/python build/audit_ci_unit_runner.py`.
The source runner uses the previously pinned MCP v2 consumer; it is not an
installed-release acceptance run.

[Source/run identities](windows-cache-resource-identity/source-and-run-identities.json)
retain artifact identities, the full module hashes, timestamp evidence and
hashes of unchanged delivery inputs. [The manifest](windows-cache-resource-identity/manifest.json)
binds all retained evidence files. The immediate next action is review of this
diagnostic-only patch. Any subsequent live probe or failed-job retry must
remain a separate observation and preserve the original failed receipt.
