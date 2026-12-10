# CLI 0.2.32 · release inputs and local rehearsal

[Core 0.1.23](https://github.com/levencode-labs/deploom-core/actions/runs/48523447437) and
[MCP 0.2.35](https://github.com/levencode-labs/deploom-mcp/actions/runs/48525644203)
are public. The initial observation retains the pre-publication 404 for MCP.
The next observation verified all four immutable MCP assets and both main checks.
The published wheel is 3,299,064 bytes. The source commit is
`3cca15d1aa968464182fdd6efa172796eb92e873`, with Core
`c82cc9ff459960f8e814516ef90a262243df32d6` and Skill 2.0.33.
Standalone Core uses a later revision. Both Windows and POSIX pin the wheel with
SHA-256 `b5f0d55a716e61e16b9a765f28ee52f32c54cf882abb4cc97e1a42e50c947269`.
The Actions candidate and the data reader have separate hashes and no delivery authority.

## Scope of the receipts

- Reproduce the release observation with `python -B qualification/p123/read_components.py --component mcp`.
- The Linux x64 rehearsal used Python 3.13, hash-locked dependencies and the installed wheel.
  R01 passed 17 tests, R02 passed 11, with the historical inputs named in the receipt.
  Edition checks ran against all 1,551 source records with the retained 0.2.33 reader.
  These local freshness signatures are test fixtures.
- The early native lifecycle receipt covers a temporary Linux build
  (`3c326c644f3d28bbdd342a84c91fec525cc9eabe57e8a2a6ad93a8df42bc6ef0`)
  made before documentation changes. Local network namespaces were unavailable (EPERM).
  The observed proxy logged zero requests. The official matrix still requires Linux
  network namespaces, macOS sandboxing and Windows proxy observations.
- Review of the initial seven blocking Semgrep findings was limited to two exact source
  files and one rule. The initial three timeouts were rechecked with 120 seconds.
  Two workflow rules reported 136 parser warnings for 68 steps across 28 workflows.
  Review found no literal curl, wget, eval or Invoke-Expression in those steps.
  Automated shell parsing remains incomplete. See the scanner receipts and
  `ci/reviewed-process-calls.json` for the narrow review.

## Boundaries

The PR and main runs of **Postmerge CLI offline qualification** independently retain
the four native archives, real 0.2.31 rollback, controls for all three clients,
installed corpus results, per-platform receipts, payload comparison and Trivy inventory
for 90 days. The workflow checks the exact PR head or main commit using the published
wheel. The signed npm release still requires the ordinary tag workflow, registry
verification, provenance and an installation outside the checkout.
The rehearsal and registry vacancy observation do not certify publication.
