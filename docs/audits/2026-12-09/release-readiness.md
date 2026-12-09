# Published-runtime guard and release readiness — 2026-12-09

This separate follow-up is based on npm main
`f28178ccbed1747b5550f0e3a9530e6b95617ce3` after audit PR #193. It does not
rewrite the original audit, historical Stage A, or claim a new publication.

## Confirmed gap and correction

`ci/installed_release_guard.py` previously checked the known Stage A
version/MCP/Core tuple but accepted **any** lowercase 64-hex wheel digest in
the caller's lock. A different well-formed digest therefore passed the
publication-authority check. The installed-origin checks compared the runtime
against that same caller-supplied digest; they did not independently establish
that the digest belonged to the reviewed published release.

The guard now selects a reviewed `PUBLISHED_RELEASES` entry by exact version
and requires its MCP commit, bundled Core commit and **actual published wheel
SHA-256**. The initial allowlist contains only MCP **0.2.34**. The canonical
repository/tag/URL checks, installed origin, `PYTHONPATH` refusal, payload and
Core inventory checks remain in place. A candidate cannot declare itself
published; **0.2.35 remains rejected**. The historical `STAGE_A` tuple is
unchanged. Current lock errors use `PUBLISHED_RELEASE_LOCK_NOT_READY` /
`PUBLISHED_RELEASE_LOCK_INVALID`; historical Stage A receipts remain historical.

The admitted wheel was downloaded again from its canonical release URL on
2026-12-09. Its **3,187,488 bytes** hash to
`38bf385854cedb97734d5f86d38803d2bba49ce106a1e36d3bded2b89cabc5ad`.
Its embedded manifest identifies MCP 0.2.34 and Core
`8c65fc7311062169d1b1e058c5463a39efaed3d9`. The GitHub asset metadata reports
the same hash and size. Receipts:
[wheel bytes](release-readiness-evidence/published-mcp-0.2.34-wheel.json) and
[release metadata](release-readiness-evidence/published-mcp-0.2.34-metadata.json).

The observed GitHub release has `immutable: false`. This is a **verified
published hash-pinned asset**, not a claim of GitHub platform immutability.
Component publishing enforces its own no-overwrite/reconciliation checks.
The separate npm downstream verifier requires GitHub `immutable: true`.

## Regression evidence

| Check | Result and retained evidence |
| --- | --- |
| New wrong-but-well-formed digest test against the previous guard | **FAIL**, `ValueError not raised`; [baseline receipt](release-readiness-evidence/wrong-valid-digest-before.log) |
| Published guard and separate candidate identity tests after the fix | **13 PASS**; [focused receipt](release-readiness-evidence/focused-tests-after.log) |
| Complete `ci/test_*.py` source unit suite after the fix | **78 PASS**; [full receipt](release-readiness-evidence/ci-unit-tests-after.log) |
| Historical tuple and current stable delivery locks | Unchanged; [input identity receipt](release-readiness-evidence/unchanged-release-inputs.json) |

The focused command is run from `ci/`:

```text
../build/audit-venv/bin/python -m unittest -v test_installed_release_guard test_installed_knowledge_candidate
```

The full source unit invocation is
`env -u PYTHONPATH build/audit-venv/bin/python build/audit_ci_unit_runner.py`.
It uses Python 3.12.16 and the existing hash-locked cache CI dependencies. The
runner inserts the exact MCP v2 consumer source, `cache/` and `ci/` into its
unit-test process; it does not qualify an installed release. Its consumer pin
is `2306152056667c4a60f2b66aa8d1dfda1ff7b365`. The source-unit result and the
public wheel readback above do not substitute for native installed acceptance.

## Remaining release order

1. Merge accepted Core changes and repin MCP's gitlink plus generated release
   inventory. Require the exact new main CI results and retain failures.
2. Obtain the actual successful MCP main `installed-candidate-distributions`
   artifact. Bind its observed run/artifact IDs, archive and wheel hashes,
   Core inventory and Skill hash in npm's nonpublishing candidate stage. Run
   the original four native targets and aggregate their actual archives.
3. Use the existing protected-main procedure in the components'
   `docs/RELEASING.md`: annotated `v0.1.23` / `v0.2.35` tags at accepted
   commits, then the ordinary release workflows. The legacy version-bumping
   bootstrap must not be used for versions already prepared in source.
4. Read back the published component bytes. Only then add the verified
   MCP 0.2.35 tuple to this allowlist and update both stable wheel locks in a
   separate npm 0.2.32 release PR. Keep Stage A and original failure receipts.
5. Qualify the actual release archives, publish via `npm-v0.2.32`, and require
   the registry/native/rollback/provenance readback before release acceptance.

Candidate source identities and archive/wheel hashes can be fully prepared
before stable tags. The final **published** wheel hash cannot be assumed from
that candidate: the component release rebuilds on Windows/Python 3.12 while
the retained candidate comes from Ubuntu/Python 3.13. Stable locks must wait
for the actual published bytes. The release PR also needs a reviewed
premerge published-wheel Windows qualification path: the old PR #151 special
case is historical, and `release: true` deliberately requires main ancestry.

No stable lock, package version, signing key, knowledge corpus, publication or
paid model run is changed by this follow-up. Evidence file hashes are listed
in [the evidence manifest](release-readiness-evidence/manifest.json).
