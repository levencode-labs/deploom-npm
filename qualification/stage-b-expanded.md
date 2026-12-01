# Pre-Codex environment qualification

The expanded workflow requires **20 environment legs and 104 scenario executions**.
A complete source-bound `stage-b-acceptance.json` is the acceptance artifact. This
file describes required execution; it does not claim that a native run has passed.

| Suite | Runner and architecture | Package manager / browser | Legs | Scenarios |
| --- | --- | --- | ---: | ---: |
| Prettier 2.8.8→3.0.0 and Zod 3.25.76→4.6.7 | Ubuntu 22.04 x64, Windows 2025 x64, macOS 15 arm64 | npm 11.16.0, pnpm 10.29.3, Yarn 4.12.0 PnP | 9 | 18 |
| TypeScript 5.9.2→6.0.3 project references | Ubuntu 22.04 x64, Windows 2025 x64 | npm, pnpm isolated links, Yarn PnP | 6 | 48 |
| Same TypeScript project references | macOS 15 arm64 | npm | 1 | 8 |
| Coupled React/Router/transition migration | Ubuntu 22.04 x64, Windows 2025 x64 | Chromium 141.0.7390.37, revision 1194; desktop and mobile viewport | 2 | 20 |
| Same coupled UI migration | Ubuntu 22.04 x64 | Firefox 142.0.1, revision 1495; desktop | 1 | 5 |
| Same coupled UI migration | macOS 15 arm64 | Playwright WebKit 26.0, revision 2215; desktop | 1 | 5 |

Node 24.18.0, Python 3.13.9, Playwright 1.56.1 and esbuild 0.25.10 remain
pinned. The Windows runner uses the explicit `windows-2025` label instead of
`windows-latest`. Runner labels pin OS families; GitHub refreshes VM images.
Receipts therefore require and retain the actual `ImageOS` and `ImageVersion`,
along with Node architecture and OS, rather than claiming immutable VM images.
The browser reports bind both the launched executable and the launch file;
WebKit's `pw_run.sh` hash is not substituted for its native executable hash.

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
