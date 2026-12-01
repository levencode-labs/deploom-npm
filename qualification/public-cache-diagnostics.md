# Retained diagnostics for strict public cache qualification

The Windows package probe still requires two installed profiles to fetch the
public data cold, then obtain the exact pair of empty conditional responses for
the OSV pointer and records index. A repeated body, including a byte-identical
body with a different ETag, fails the gate. There is no automatic gate retry.
The signed snapshot, tamper rejection and registry advisory fallback checks
remain unchanged.

`ci/probe_public_cache.py` now retains a sibling `*-receipt.json` on success or
failure. The Windows archive job uploads `build/live-cache-receipt.json` with
`if: always()` and 90-day retention. The receipt binds the probe and installed
public-cache/shared-records Python modules by SHA-256, records the installed
MCP/Python versions and GitHub run/attempt identity, and retains bounded cold
and warm request observations.

The observer wraps the installed opener's `open()` method. It passes the same
request arguments to the same opener and returns the original response or
re-raises the original HTTP exception. It does not replace redirect policy,
change conditional headers, add requests or alter the installed retry budget.
Observations include status, elapsed time, allowlisted public cache headers,
body byte count/hash and ETag hashes. Signed redirect URLs, query strings,
cookies, authorization headers and arbitrary headers are not recorded.

A comparison labels facts such as `UNCHANGED_BYTES_NEW_ETAG`,
`UNCHANGED_BYTES_FULL_RESPONSE` or `CHANGED_BYTES`. It keeps `cause: UNCLASSIFIED`:
HTTP headers and byte relationships do not prove a CDN or deployment cause.

## Historical incident remains unclassified

The first attempt of
[Windows run 46579411587](https://github.com/levencode-labs/deploom-npm/actions/runs/46579411587)
failed at the warm records index in job `142410108323`. The same 765 bytes
retained SHA-256
`bd175e44ab1e1dd4bbccc7e4035024505ccaf89a79657d588aebc3495720954f` while the ETag
hash prefix changed from `5b52043e00165cbe` to `aaefa1ee464c10af`. That observation
is compatible with an unchanged-body/changed-validator response, but the
original headers were not retained, so this change does not retroactively close
its cause. The unchanged-head rerun and subsequent main run passed; those later
passes are separate observations.

The six no-network diagnostic tests cover unchanged-body rejection, successful
empty conditional responses, factual classification, transparent transport
observation, preservation of HTTP exceptions and bounded/redacted metadata.
