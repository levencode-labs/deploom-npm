# Candidate input binding to accepted MCP main — 2026-12-09

This proposal was prepared in an isolated worktree based on npm main
`1265db33793a34f955787e337ed9f0cd28053721`. It changes only the candidate
bindings in `qualification/postmerge-cli/stage.py` and the matching artifact
download URL in `.github/workflows/postmerge-cli-qualification.yml`.
**It does not accept a native CLI release or update a stable runtime lock.**

## Observed main artifact

| Identity | Verified value |
| --- | --- |
| MCP main | `3cca15d1aa968464182fdd6efa172796eb92e873` |
| CI run | [48365381592](https://github.com/levencode-labs/deploom-mcp/actions/runs/48365381592), attempt 1 |
| Workflow / event / branch / result | `.github/workflows/ci.yml` / `push` / `main` / completed, success |
| Artifact | `16313534399`, `installed-candidate-distributions`, not expired |
| ZIP size / SHA-256 | 6,686,951 bytes / `055f5d0a1ce168e3f188989ca16f6f94d3c31142a6d6742f015701cbbde8a6e9` |
| Wheel size / SHA-256 | 3,298,980 bytes / `43790abdb6787555f28727f184eee7485030974215038441b8bdb96c30b6d124` |
| Embedded MCP / Core versions | 0.2.35 / 0.1.23 |
| Embedded Core commit | `c82cc9ff459960f8e814516ef90a262243df32d6` |
| Core content SHA-256 | `a772b5a22948d13ace9e21e88d785bd947ba825c20be81242d5b3d9c8bfd917a` |
| Skill contract / bundle SHA-256 | 2.0.33 / `b0b7736e705ce670728e7c1718f961d56f53b4750a420bc5132c4681df10b250` |

The original downloaded ZIP matches GitHub's declared digest and size. It
contains exactly the .35 wheel and sdist. All **161** bundled Core files match
their inventory and the actual Git source bytes at `c82cc9…`. That commit is
an ancestor of Core release main `209c5026c3b029a84677104756659ce985ac341b`;
both have tree `a7a81c65c7b1c12c3c47871936e0689078de12b5`. Their commit
identities remain distinct. All **13** Skill files, the Skill inventory,
contract version and manifest digest were verified from wheel bytes.

The PR #86 rehearsal artifact is not used. Its wheel and ZIP hashes differ
from these actual main bytes; version or source-tree similarity is not a
substitute for the main artifact identity.

## Local checks and boundaries

- Existing candidate unit suite: **13 PASS**.
- `stage.py artifact-metadata`: PASS against live public GitHub metadata.
- `stage.py extract` and `stage.py wheel`: PASS on the downloaded main ZIP.
- `stage.py registry`: exact npm 0.2.32 endpoint returned 404; genuine previous
  0.2.31 and its registry integrity were recorded. CI must recheck vacancy.
- `stage.py stage`: source version remains .31; only the separate staging
  directory becomes .32 and consumes the exact verified local candidate wheel.
- Published .34 lock still passes its guard; candidate .35 is still rejected
  by the published-release allowlist. Stable locks, package version and guard
  are byte-identical to the worktree base.

No native four-target run, CI dispatch, model call, publication or signing was
performed by this preparation. The actual component release may rebuild
different wheel bytes. Its later stable lock must use observed published
bytes, not this Actions artifact digest. Earlier Windows/Pages failures and
the separate diagnostic correction remain separate retained evidence.

## Original four-target acceptance to run

The existing workflow first qualifies registry vacancy, the exact main
artifact, all four genuine published .31 archives/attestations, and the portable
Windows solver. It then retains every original native target:

| Target | Runner | Required installed checks |
| --- | --- | --- |
| Linux x64 | `ubuntu-24.04` | Native offline archive, normal clients/Skill, real .31 → .32 → .31 lifecycle under loopback-only network |
| Linux ARM64 | `ubuntu-24.04-arm` | Same native/lifecycle checks on ARM64 |
| macOS ARM64 | `macos-15` | Same native/lifecycle checks under the existing loopback sandbox |
| Windows x64 | `windows-2025` | Offline archive, clean Server Core container, normal clients/Skill, real lifecycle with observed proxy/launcher/mirror controls |

`acceptance` requires registry, candidate-input, previous, solver, POSIX and
Windows results all to be successful. It binds the four actual archives and
installed receipts into `unified-candidate-acceptance`. A failed, cancelled or
missing target is not accepted. The workflow retains its existing matrices,
conditions, timeouts, lifecycle tests and runtime identity checks.

Evidence: [main CI](candidate-main-binding/main-ci.json),
[artifact metadata](candidate-main-binding/artifact.json),
[byte/source/Skill verification](candidate-main-binding/byte-verification.json),
[candidate tests](candidate-main-binding/candidate-unit-tests.log),
[staging and unchanged inputs](candidate-main-binding/stage-smoke.json),
[registry observation](candidate-main-binding/registry.json), and
[evidence manifest](candidate-main-binding/manifest.json).
