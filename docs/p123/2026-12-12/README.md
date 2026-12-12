# DepLoom npm 0.2.32 publication and readback

The [release run](https://github.com/levencode-labs/deploom-npm/actions/runs/48626992812)
completed on the second attempt. The source was the accepted merge
`bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8`. The annotated tag object
was `4b1dc1b452092294951eaf5ec86e6ea3cfddd9af`. Attempt 1 had no runner
assigned to the macOS job and did not publish. Only the cancelled job and
its dependents needed a retry. The workflow skipped the standalone historical
offline-evidence job by design when called with an exact published version.

[Registry delivery](https://www.npmjs.com/package/@levencode/deploom/v/0.2.32)
became visible at 04:05 UTC on 12 December. The final distribution tags at
readback were latest 0.2.32 and next 0.2.21-next.4. The public registry bytes
match the Windows release asset. With the timestamp-dependent POSIX payloads,
the three public digests differ from the pre-tag builds. The verified
[published receipt](npm-032.json) binds the actual hashes, source and signer,
all five GitHub subjects and the registry SHA-512 subject to this run. It
compared all 310 MCP files in **each** package against the released wheel.
[Release assets and retention dates](release.json) are separate from the
[pre-tag results](https://github.com/levencode-labs/deploom-npm/actions/runs/48530061832).

[Installation logs](registry-clients.json) show the registered Claude, Codex
and OpenCode MCPs on Windows x64, Linux x64, Linux ARM64 and macOS ARM64.
The Windows consumer also ran 0.2.31 → latest (0.2.32) → 0.2.31. See the
[two public components](components.json) for the separate Core 0.1.23 commit,
the bundled Core revision c82cc9ff, the MCP 0.2.35 wheel and Skill 2.0.33.
The [public data verification](released-public-data-verification.json)
and [data-only comparison](public-data-verification.json) came from
[artifact 16564373763](https://github.com/levencode-labs/deploom-npm/actions/runs/48865870918/artifacts/16564373763)
with SHA-256 16c50c989544a5be9163855dbd6c7ff3e28906e1c9cf89eb9015ba9992c0a30f.

## Independent checks

* Linux x64, Python 3.12.16, GitHub CLI 2.107.0, isolated Node 22.24.0,
  npm 10.9.11 and Codex CLI 0.165.0. No model calls. During an initial
  registry install the local-only flag correctly required a platform archive.
  A separate online installation outside the checkout used the ordinary
  unversioned npm command. The registered server planned a patch and the
  installed tool applied it. The installed verifier matched 315 files,
  including distribution metadata. Local paths in the logs were redacted.
* The Linux x64 [published archive lifecycle](linux-rollback.json) used
  SHA-256-verified public 0.2.31 and 0.2.32 archives and the released 0.2.35
  wheel. It observed the local proxy, exercised failed activation and recovery,
  offline and private knowledge, corruption controls and real rollback.
  The reused probe keeps its original non-publishing scope. The release
  identity comes from the separate public readback. The new native workflow
  runs that probe with Linux network namespaces, the macOS network sandbox
  and Windows proxy observation. It uploads inputs.json and receipt.json for
  90 days. This probe exercises Codex. Three-client coverage comes from the
  tag workflow above.
* The local combined tests used Node 24.24.0, Python 3.12.16, the sources
  of #202 at 12befbe6, #206 at db2008ac and the verifier in this PR,
  with the original .32 locks. 44 Node tests, 19 checks and 8 generated
  tests passed. The .36 production wheel is still required for .33.
* The first-wave helper and historical checks remain intact. The
  [MCP tag helper](mcp-tag/README.md) is limited to the second release
  at 435cd5be. The production edition approval is a separate action after
  installed acceptance. No release lock, tag or production setting is
  changed by these checks.

## Reproduction

Run the following commands before the next change of latest. The frozen
receipts record what was available at the time. The live verifier deliberately
checks the current latest tag for both .32 and .33. The historical .31 replay
uses its own exact anchors.

```sh
python -B -m unittest discover -s qualification/p123 -p 'test_*.py'
python -B qualification/p123/read_components.py
python -B qualification/p123/read_npm.py --version 0.2.31 --commit a000d33d72aa47fd734cc627a30bbf5c76d7a37d
python -B qualification/p123/read_npm.py --commit bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8
```

After .36 and .33 are released, run the component verifier with
`--channel wave2` and the npm verifier with `--version 0.2.33 --commit "$ACCEPTED_NPM_033_SHA"`.
The latter requires the reviewed allowlist, release metadata, immutable
MCP wheel, exact tag and provenance. Missing public inputs cannot pass.
