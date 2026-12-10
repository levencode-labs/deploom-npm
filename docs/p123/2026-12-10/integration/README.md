# Independent integration checks, 2026-12-10

- Core d9f6e149994c9587fe4c375d9e801008bf93e69d: [main CI](https://github.com/levencode-labs/deploom-core/actions/runs/48508985671)
  and ../core-main (127 tests and local source/wheel/installed bytes of seven modules).
  This supersedes the **initial Core main** for tag creation after PR 52. The first
  MCP release still embeds the earlier c82cc9ff459960f8e814516ef90a262243df32d6.
- Re-run `python qualification/p123/read_components.py` after the two component workflows
  publish. See [instructions](../../../../qualification/p123/COMPONENT_READBACK.md).
  observed-history.json retains the original redirect rejection in the readback helper;
  previous-releases-readback.json is the successful real historical control using
  the reviewed redirect destination and exact asset digests. Both wave1 observations
  were HTTP 404 at the recorded times. No new release identity was inserted.
- [Historical candidate](https://github.com/levencode-labs/deploom-npm/actions/runs/48374082914):
  metadata and expiry in artifacts.json; the aggregate ZIP was downloaded
  and verified. The first CLI selector run lost its historical inputs;
  [the final selector](https://github.com/levencode-labs/deploom-npm/actions/runs/48507305590)
  verifies all four retained platform archives. This cannot certify a published npm version.
- Playground [main CI](https://github.com/levencode-labs/deploom-playground/actions/runs/48507726398)
  and public GET results for the six changed runtime files on Pages plus nine mirror
  objects are recorded here. The mirror's archive matches the catalog. Hosting adds
  two script elements to live HTML; byte identity is not claimed for served HTML.
- p3-independent-recheck.json checks the raw 90 observations from
  [native comparison](https://github.com/levencode-labs/deploom-mcp/actions/runs/48506546098).
  No timing samples were added.

## Diagnostic projection

Source contract check on Python 3.12.16 / Node 24.22.3. MCP b8bf7e869ba8d92939d2c5de352f7ffcfc3c3142
with its pinned upstream, CLI 745d616f04a53f01962a8aa0739211792cd99e52, Playground
2ae2d046a76c1927727374d3df5ac85235be9529. From this checkout with the MCP test dependencies:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=../mcp-v4-integration/src:../mcp-v4-integration/tests python qualification/p123/diagnostic_projection.py ../npm-diagnostics ../playground
```

The fixture prepares isolated OSV and signed knowledge using a test key. Each actual
MCP tool response must match its own wire form and both human renderers and pass the
Playground projection with the same source decisions, observations and actions. The
tool runs under a network guard with a before/after file comparison. The only added
presentation fields are a selection label and empty active-profiles map, not a fake
runtime identity. This checks **source projections**, not a published installation.
The first harness attempt used a Python SDK attribute instead of the actual wire alias.
The original exception is retained with machine path prefixes replaced; the final check
uses model_dump(by_alias=True). All eight cases passed.

## Delivery after the receiving-project wave

PR 198 retained the original evidence. PR 201 added ten advisory records: 1551
records across 697 packages and 1535 transitions. Native and manager qualification
[48510568621](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621)
passed 26 jobs including the manifest and collection. All 25 retained ZIPs match
GitHub digests. See the [coverage map](../../../COVERAGE.md) and its linked jobs.

The [fixture selector](../../../../qualification/p123/retained-fixture/README.md)
keeps the released 0.2.34 tests pinned while allowing a lifetime-aware retained
fixture only after the future release is actually installed and approved.
The current allowlist cannot accept a local candidate.

npm-current-readback.json binds today's public npm 0.2.31 tarball and its SLSA
provenance to historical native deployment checks. No new package is claimed.
offline-profile-readback.json uses the real source CLI (745d616) and isolated
MCP 0.2.36 test wheel from [the second wave](https://github.com/levencode-labs/deploom-mcp/pull/90),
without a local cache. Two synthetic active profile labels intentionally select
a different runtime from the invoking CLI and report missing data. The third
profile binds the same candidate to the *old* CLI lock and must report incompatible
pins and exit 2. These are diagnostic controls only, not proof of client activation.
To reproduce under Linux, use the local candidate environment:
`python -I -B qualification/p123/profile_readback.py ../npm-diagnostics ../playground`.
