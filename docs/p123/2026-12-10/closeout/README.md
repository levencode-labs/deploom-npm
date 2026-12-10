# P1 / P2 / P3 · independent verification checkpoint

All references below are for the public DepLoom repositories only. The earlier
[plan and baseline](https://github.com/levencode-labs/deploom-npm/blob/a023d7e67e9623938a802c63207035e170a147bc/docs/p123/2026-12-10/PLAN.md)
precede the implementation. The switch to Core d9f6e149994c9587fe4c375d9e801008bf93e69d
is intentional for the standalone release. MCP 0.2.35 still embeds c82cc9f.

| Area | Evidence | Decision |
| --- | --- | --- |
| P1-A | npm #197, #202; source/installed historical readback, selector receipts | Accepted source and candidate controls only. Release and ordinary install on new bytes BLOCKED pending annotated tags, readback, locks and four native gates. |
| P1-B | npm #198, #201, run 48514772161 | Signed revision 101 and released-reader live verification PASS. All 10 cases retained (6 no migration change, 4 repaired). |
| P2-A | npm 48510568621, 48512589286; 48515663055 | Knowledge: 14 native cases + 10 manager profiles. Four selector platforms pass with candidate 0.2.35; no extrapolation to a release. |
| P2-B | MCP #87, #89, #90; npm #200, #202 | 11 predicate families; 17 typed bindings. Compatible signed v2/v3 remain live, v4 public gate closed. |
| P2-C | MCP #88; npm #199; Playground #22 | Pages and mirror published. Real local wheel with source CLI, synthetic profiles and public v3 pass. Not actual client activation. |
| P3-A | MCP 48506546098 | Warm workspace 24.966 to 13.143 ms; cold regressions 5.63–10.84%. Candidate only. |
| P3-B | Core #52, MCP #90 | Core on main. New gitlink in second-wave candidate only. |

## Reproduction and evidence

- [Revision 101: archived public bytes, verification and receipts](https://github.com/levencode-labs/deploom-npm/tree/1567bddca2877ffd421f65b8917d979f7b0a2fc2/knowledge/review/receiving-20261210/revision-101). See also [retained original receiving-project evidence](https://github.com/levencode-labs/deploom-npm/tree/c3992997df29460cc26bf5f9db3c49f388c65c32/knowledge/review/receiving-20261210).
- [Living release guards and profile check](https://github.com/levencode-labs/deploom-npm/tree/f3cc35d33184d0025f12a952f317ac75e725672a/qualification/p123) and [historical installed evidence](https://github.com/levencode-labs/deploom-npm/tree/f3cc35d33184d0025f12a952f317ac75e725672a/docs/p123/2026-12-10/integration).
- public-101-profiles.json: run profile_readback.py with the isolated local MCP
  0.2.36 Python, CLI 745d616 and Playground 2ae2d04, --public-revision 101.
  CLI version field 0.2.31 is source metadata. Codex and Claude profile tests:
  runtime READY / MATCH_FOUND, PARTIAL expected because OSV was not supplied.
  Deliberate OpenCode version and wheel mismatch: INCOMPATIBLE as intended.
  No credentials, private projects, real profiles or paid model calls.
- compare_mcp.py: use the downloaded 16388850741.zip, the matching local dist/
  folder and optional user-path ZIPs named by numeric artifact ID. Verified
  every RECORD entry, all source files and module digests from seven receipts.
  See compared-mcp.json. The local and Actions generators differ. Neither
  archive SHA is a permitted replacement for a released digest.
- selector/*.json are extracted receipts with normalized line endings.
  All *.zip.b64 files preserve the original ZIP, including the Stage B
  failure. Decode base64 and check byte length / SHA-256 against artifacts.json.
  Hashes, expiry and links there are GitHub's ZIP identities. This checkpoint
  and other committed evidence have no Actions retention timer.
- retries.json and mcp-ci-history-final.json keep failure and cancellation
  observations distinct from later jobs. The two Windows timeouts are
  unrelated: one uncovered floating-point drift, one was fixture preparation.
  Main Stage B Windows Chromium observed 0.999597 instead of 1 in baseline on
  job 149034360943. The original retry passed. npm #203 waits for exact opacity
  in both cycles. Its first source exceeded the verifier budget by six bytes;
  the final comment is shorter and the active evidence digest updated.
  Prior historical receipts remain pinned. No signed content was altered.
- workflows.json includes historical and intermediate runs; skipped Stage A
  and performance checks cannot qualify production. No tag or existing asset
  was replaced. MCP #53 and npm #156 remain separately scoped.
