# Portable Python entry points in npm PR #206

[PR #206](https://github.com/levencode-labs/deploom-npm/pull/206) is an independent follow-up at `db2008acb2c798b9937903c68f4a493fb92964ae`. The release candidate on `bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8` does not contain this change. Keep the supported CLI as the entry point. The older private pip scripts can refer to the assembly directory after relocation. See [the original comparison](../posix-diff/report.json).

## Independent package inspection

[Native build](https://github.com/levencode-labs/deploom-npm/actions/runs/48533438800) · [Windows](https://github.com/levencode-labs/deploom-npm/actions/runs/48533438860) · [run and artifact index](../checks-npm-db2008ac.json).

The Windows [launcher](../48533438860/windows-launcher-ownership/windows-launcher-ownership.json) and [cache](../48533438860/windows-public-cache-diagnostics/live-cache-receipt.json) receipts record GitHub's test merge `15f3c839671fe976ee2be3303e1e03362afdf245`. Its parents in order are `bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8` and `db2008acb2c798b9937903c68f4a493fb92964ae`. Its tree `284a29cf56d3cb7081a51fec168364b03d31fd45` matches the PR head exactly. Both profiles received two HTTP 304 responses with empty bodies under the original strict policy.

[macOS attempt 1](job-149106493133.json) ended after 15 minutes in the queue with runner ID 0 and no steps. The overall workflow reported failure. [The first run snapshot](attempt-1.json) includes both successful Linux builds. Only the cancelled job was requested again. [The second macOS job](job-149115746619.json) passed on the same head. The independent ZIP checks use the actual artifact digests from both attempts.

Place each original POSIX artifact ZIP in `../48533438800/<artifact-id>.zip` and supply the published [MCP wheel](https://github.com/levencode-labs/deploom-mcp/releases/download/v0.2.35/deploom_mcp-0.2.35-py3-none-any.whl) as the argument of `python -B check_packages.py` from this directory. The checker reads the archives without executing the package. It verifies the Actions ZIP digests, nested runtime digests, the complete set of 310 MCP modules and resources, the 11 executable scripts and their hashes and lengths in nine RECORD files. The expected result is in [posix-ci.json](posix-ci.json). Cross-platform equality is limited to these scripts and the expected release files. The entire archives are platform-specific.

## Local relocation and lifecycle

On Linux x64 a temporary copy of the 0.2.32 package was repacked locally. The embedded pip generated fresh entry points in a directory containing spaces. The inventories cover bin files and distribution RECORD files. `original.json` precedes regeneration, `before.json` follows regeneration and `after.json` follows relocation. The comparison in `verify.py` checks the exact set of 20 changed files and 11 updated RECORD rows. The command-line tests in [node.log](node.log) passed 42/42.

The first run ended with exit -9 on the *previous* 0.2.31 setup with temporary files in tmpfs. The specific cause remains unknown. See [trace](lifecycle.log) and [receipt](lifecycle-initial.json). Repeating the same sequence with disk-backed temporary storage passed setup, recovery, update, exact release payload checks, corruption tests, private and offline modes and rollback. See [log](lifecycle-disk.log) and [receipt](lifecycle-pass.json). The proxy observed zero requests. This scope does not establish kernel-level network isolation.

## Local merge rehearsal

Merge the following heads in order with the normal Git merge strategy.

| Pull request | Head |
|---|---|
| [#202](https://github.com/levencode-labs/deploom-npm/pull/202) | `12befbe63c6c69d25c7bd0f92bec57f3ffc13277` |
| [#205](https://github.com/levencode-labs/deploom-npm/pull/205) | `623507a0f88cc84d7a985b02e04770483e211f44` |
| [#206](https://github.com/levencode-labs/deploom-npm/pull/206) | `db2008acb2c798b9937903c68f4a493fb92964ae` |

The resulting local tree is `4d3e3337e355a52451470c7126b8e7df30587c6e`. No conflicts occurred. Package versions, runtime lock inputs and the publish workflow still match the 0.2.32 release candidate. Test logs cover [44 CLI tests](combined-032-node.log), [16 post-merge CLI tests](combined-032-matrix.log) and [14 preparation and readback tests](combined-032-qualification.log) plus the nested suite. This rehearsal does not qualify npm 0.2.33. Final qualification requires the public 0.2.32 release, public MCP 0.2.36 assets and dedicated native checks on the resulting inputs.
