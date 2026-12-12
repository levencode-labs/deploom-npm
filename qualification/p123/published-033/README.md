# Release acceptance for @levencode/deploom 0.2.33

This is the acceptance record for the second public delivery. See the [original plan](../../../docs/p123/2026-12-10/PLAN.md), [registry readback](../../../docs/p123/npm-033/npm-033.json) and [four published rollback receipts](../../../docs/p123/npm-033/replay/manifest.json).

| Area | Accepted result and evidence |
| --- | --- |
| P1-A | [Published CLI](https://github.com/levencode-labs/deploom-npm/actions/runs/48951211246), MCP 0.2.36, Core 0.1.23, Skill 2.0.34. [Published upgrade and rollback](https://github.com/levencode-labs/deploom-npm/actions/runs/48953720910) passed on all four targets. Windows measures proxy traffic. |
| P1-B | [Ten new recipient records](../../../docs/COVERAGE.md) across six projects. Eight behavioral and two type checks. |
| P2-A | [26 jobs](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621). The defined unsupported outcomes for pnpm and Yarn PnP remain explicit. |
| P2-B | [Signed v4 deployment](https://github.com/levencode-labs/deploom-npm/actions/runs/48955162683) and [independent public verification](https://github.com/levencode-labs/deploom-npm/actions/runs/48955979711) for revision 108. All 1,551 records verified, including 17 typed bindings. |
| P2-C | [Diagnostics projections](../../../docs/p123/2026-12-10/integration/diagnostic-projection.json) and [Playground](https://github.com/levencode-labs/deploom-playground/pull/22). Installed Linux CLI and local Playground adapter agree on six sources before and after explicit v4 refresh. |
| P3-A | [Paired measurements](https://github.com/levencode-labs/deploom-mcp/actions/runs/48506546098). Warm two-workspace median decreased from 24.966 to 13.143 ms. Cold medians increased within the preregistered limits. |
| P3-B | [Core transport checks](../../../docs/p123/2026-12-10/core-main/transport.json) and [released component identities](../../../docs/p123/2026-12-12-wave2/components.json). The bundled Core revision matches the standalone release. |

## Additional Linux stdio check

The [workflow](../../../.github/workflows/p123-published-stdio.yml) provisions a temporary Codex profile from the exact public npm archive. Only the explicit refresh sets the v4 opt-in. The probe runs with the installed interpreter in an isolated network namespace after the online setup and refresh. No model session, paid call or project edit is needed.

The [signed edition receipt](typed-public.json) was extracted from [the Pages readback](https://github.com/levencode-labs/deploom-npm/actions/runs/48955162683/artifacts/16608489854). Its bytes also matched the pre-deployment and monitoring receipts. This historical check deliberately pins the accepted index. A newer or expired publication requires a separate reviewed input. The workflow runs for changes to this check or by manual dispatch.

For the TypeScript 5.9.2 → 6.0.3 baseUrl rule the same project skeleton has a matching config, a fully inspected negative or a missing config. For the React DOM 19.0.0 → 19.3.1 recipient the declared npm version matches, conflicts or is unknown. A matching manager alone cannot establish all narrative conditions. Each test compares pinned evidence, the full and compact EDITS paths and the proposal digest. The large batch also has to retain its contradiction and uncertainty. Project inputs and the signed database must remain unchanged.

A sandbox without the Linux process ownership interface produced PROCESS_TREE_OWNERSHIP_UNAVAILABLE in the local stdio test. The probe records a partial observation and exits 2 on this host limitation. CI requires exit 0. The three TypeScript decisions were already verified through the installed handlers against production signatures in both Pages jobs.
