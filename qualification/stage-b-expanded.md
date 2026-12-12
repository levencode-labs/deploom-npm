# Pre-Codex environment qualification

The expanded workflow requires **20 environment legs and 104 scenario executions**.
A complete source-bound `stage-b-acceptance.json` is the acceptance artifact. This
file describes the required execution. The [aggregate CI verification](https://github.com/levencode-labs/deploom-npm/actions/runs/48519462027/job/149059597749)
at `66e9b91a` passed all 20 legs and 104 executions. That result covers the
recorded source and environments. It did not involve model calls.

| Suite | Runner and architecture | Package manager / browser | Legs | Scenarios |
| --- | --- | --- | ---: | ---: |
| Prettier 2.8.8→3.0.0 and Zod 3.25.76→4.6.7 | Ubuntu 22.04 x64, Windows 2025 x64, macOS 15 arm64 | npm 11.16.0, pnpm 10.29.3, Yarn 4.12.0 PnP | 9 | 18 |
| TypeScript 5.9.2→6.0.3 project references | Ubuntu 22.04 x64, Windows 2025 x64 | npm, pnpm isolated links, Yarn PnP | 6 | 48 |
| Same TypeScript project references | macOS 15 arm64 | npm | 1 | 8 |
| Coupled React/Router/transition migration | Ubuntu 22.04 x64, Windows 2025 x64 | Chromium 141.0.7390.37, revision 1194; desktop and mobile viewport | 2 | 20 |
| Same coupled UI migration | Ubuntu 22.04 x64 | Firefox 142.0.1, revision 1495; desktop | 1 | 5 |
| Same coupled UI migration | macOS 15 arm64 | Playwright WebKit 26.0, revision 2215; desktop | 1 | 5 |

Node 24.18.0, Python 3.13.9, Playwright 1.56.1 and esbuild 0.25.10 remain
pinned. The Windows runner uses the explicit `windows-2025-vs2026` label instead of
`windows-latest`. Runner labels pin OS families; GitHub refreshes VM images.
Receipts therefore require and retain the actual `ImageOS` and `ImageVersion`,
along with Node architecture and OS, rather than claiming immutable VM images.
The browser reports bind both the launched executable and the launch file;
WebKit's `pw_run.sh` hash is not substituted for its native executable hash.
The macOS WebKit leg explicitly enables keyboard navigation for the
`org.webkit.Playwright` application with `AppleKeyboardUIMode=2`. The fixture
reads that native preference before launch and the schema-2 verifier requires
the exact application, key, integer value and read-back origin in the report.
The ordinary Tab-to-button assertion remains required. This is a declared
keyboard profile for the disposable CI runner, not a claim about a user's
default Safari preferences.

## Historical evidence remains separate

`knowledge/review/stage-b/qualification/` and `ci/stage_b_receipts.py` retain the
original ten-leg, 48-execution qualification unchanged. New evidence uses schema
2 in `ci/stage_b_expanded_receipts.py`; it rejects missing legs, changed scenario
sets, relabelled browsers/managers/platforms, stale-JS acceptance, changed input
or report bytes and mismatched screenshot bytes. A new complete native receipt
is required before coverage can claim the new environments.

## Workspace semantics

The exact same three source workspaces and eight assertions run under each
manager. Every case starts with clean output directories and an immutable,
offline lock installation. The case copy selects that manager's exact
`packageManager` field; retained source bytes remain unchanged. pnpm uses local
workspace links with isolated `node_modules`; Yarn uses PnP with network access
disabled, an immutable empty cache and a Node PnP loader for emitted JavaScript.
All three consumer dependency edges must resolve to the case's own workspace.
The compiler errors, emitted declaration checks, incremental rebuild and
stale-output negative control remain required across all managers.

The browser suite retains all five migration variants. Chromium also retains
its mobile viewport and touch settings. Firefox and WebKit have desktop-only
claims. Playwright WebKit is not a native Safari or physical-device qualification.
None of these synthetic fixtures constitutes paid Codex or recipient-project
acceptance.

## Review references

- [GitHub runner labels and architectures](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
- Browser versions/revisions are the `browsers.json` shipped by the integrity-locked
  `playwright-core@1.56.1` dependency, checked at execution.
- [Playwright WebKit launch script](https://github.com/microsoft/playwright/blob/v1.56.1/browser_patches/webkit/pw_run.sh)
- [Playwright's documented macOS button-focus behavior](https://github.com/microsoft/playwright/issues/41808)
- [Apple keyboard navigation behavior](https://support.apple.com/guide/safari/keyboard-shortcuts-and-gestures-cpsh003/mac)

## First expanded CI attempt and corrective changes

[Run 46616885059](https://github.com/levencode-labs/deploom-npm/actions/runs/46616885059)
on source `9d2568bbd8130b17840ceeca37593ca818d7e158` did not qualify the matrix.
The original run and its failed artifacts remain retained; the following changes
require a new run instead of treating a rerun as proof of the original result.

- GitHub resolved the `windows-2025` label to the
  `windows-2025-vs2026` image, version `20261123.321.1`. The expected image family
  was `win25`, so receipt capture correctly refused those reports. The expanded
  workflow now selects `windows-2025-vs2026` explicitly and requires
  `ImageOS=win25-vs2026`; it does not allow an arbitrary Windows image.
- The pnpm workspace fixture resolved a junction to the long Windows user path
  while Node's non-native realpath retained the same directory's `RUNNER~1`
  alias on the expected side. The checker now uses `fs.realpathSync.native` for
  both observed and expected paths. The exact local-directory equality and all
  eight migration controls remain required; no paths are lowercased or compared
  by suffix. The original pnpm failure occurred before the baseline build.
- Schema-2 receipts and aggregate acceptance now also bind the two verifier
  files and workflow to their Git blobs and SHA-256 digests. Fixture bindings
  and the immutable historical verifier remain intact.

## macOS WebKit keyboard profile follow-up

[Run 46619775467, job 142546139731](https://github.com/levencode-labs/deploom-npm/actions/runs/46619775467/job/142546139731)
on source `75fe8aad0595e3cde585fe161c66f9ad43cb7217` stopped in the baseline
variant at the assertion that Tab from the draft input focuses `Open details`.
The browser and package versions had already passed. The log retained
`actual=false` at `check.cjs:111`; it did not retain the active element or the
macOS keyboard preference. This is consistent with the OS-dependent WebKit
behavior documented upstream, but the original setting was not measured.

The next source adds the explicit application-specific profile above and
preserves the original keyboard assertions. A new complete native matrix is
required to qualify it. Early UI failures now write an `execution.json` with
`status=failed`, the stage, variant, viewport and a bounded description of the
active public fixture element before rethrowing the error. Exception messages
are represented by a digest, and arbitrary DOM text or local paths are not
included. The aggregate verifier rejects this diagnostic report; it never
substitutes for a passing execution receipt. The original failed run had no
uploaded UI artifact because its success-only report was not written.

## Portable screenshot receipt paths

Run 46622651012 passed all twenty native execution legs, including macOS WebKit,
but its aggregate verifier correctly rejected Windows screenshot paths containing
backslashes. The retained Windows artifact 15473377162 has ZIP SHA-256
`83098fe1eb8be4835bba98ad7a1d39c749e3f614d3562a24de92922db31fe4ba`;
its original execution report says `passed` and serializes six screenshot names
with Windows separators. The fixture now emits POSIX-relative receipt paths on
every host, while filesystem operations still join them to the native output
directory. The strict screenshot allowlist and byte-digest verification are
unchanged. Subsequent changes still require a fresh, complete matrix and aggregate verification.
