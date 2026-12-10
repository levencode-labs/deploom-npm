# P1 / P2 / P3 implementation, 10 December 2026

This is the execution record for the accepted seven-block assignment. Paid API
and model trials are disabled. The scope is the four public DepLoom repositories.
The corporate GitLab and other products are excluded.

## Accepted starting inputs

| Repository | Main source | Package version | Published baseline |
| --- | --- | --- | --- |
| Core | `209c5026c3b029a84677104756659ce985ac341b` | 0.1.23 | 0.1.22 |
| MCP | `3cca15d1aa968464182fdd6efa172796eb92e873` | 0.2.35 | 0.2.34 |
| npm | `72f51c1c1fa3b28dc4881fa2f6044c632f58b4de` | 0.2.31; qualified candidate 0.2.32 | 0.2.31 |
| Playground | `bed0f5faed716f5db14427c687e41b4e1ea93726` | public site | same source |

MCP bundles Core `c82cc9ff459960f8e814516ef90a262243df32d6`, an accepted
ancestor with the same tree as Core main. Its inventory SHA-256 is
`a772b5a22948d13ace9e21e88d785bd947ba825c20be81242d5b3d9c8bfd917a`.
The Skill bundle SHA-256 is
`b0b7736e705ce670728e7c1718f961d56f53b4750a420bc5132c4681df10b250`.

Source CI: [Core 48361429935](https://github.com/levencode-labs/deploom-core/actions/runs/48361429935),
[MCP 48365381592](https://github.com/levencode-labs/deploom-mcp/actions/runs/48365381592).
The other four MCP main workflows also completed successfully on the same SHA.
[Native candidate 48374082914](https://github.com/levencode-labs/deploom-npm/actions/runs/48374082914)
passed Windows x64, Linux x64, Linux ARM64 and macOS ARM64 on the exact npm main.
The four platform and aggregate artifacts expire 2027-03-09; temporary acquired
previous-version/tool inputs expire 2026-12-16. This is
`NONPUBLISHING_QUALIFICATION`, not published runtime acceptance.

Initial host: Linux x64, Python 3.12.16, Node 24.22.3, npm 11.21.3,
Git 2.56.1. Native workflows keep their declared toolchains and frozen locks;
host versions do not replace packaged-runtime inputs.

## Execution matrix

| Block | Baseline / concrete change | Acceptance | Dependencies | Initial status |
| --- | --- | --- | --- | --- |
| P1-A | Publish accepted Core/MCP, read actual release bytes, then update npm release pins and deliver 0.2.32 | source → wheel → published bytes → installed files; original four native targets, real upgrade and rollback | annotated component tags; published asset hashes; ordinary release gates | source accepted; candidate qualified; publication waiting for tag push access |
| P1-B | Freeze 10 real-project scenarios, two per direction; retain every original outcome | ≥5 independent projects; ≥1 accepted behavior/typecheck case per direction; locks, patches, commands and negative controls; signed intake/parity | cohort must be committed before execution; source repositories and registries | in progress |
| P2-A | Freeze explicit manager/native/browser cells using P1-B and retained applicable receipts | npm/pnpm/Yarn workspaces and peer/lock scenarios; native Linux/Windows/macOS; Chromium/Firefox/WebKit; unsupported modes retain refusal | frozen scenario locks; native CI runners | in progress |
| P2-B | Extend typed applicability using existing AST and batch/index machinery | positive, negative and UNKNOWN for every predicate; ordinary plan, batch/group/compact; signed compatibility or reader-first versioned migration | precise producer/consumer contract; P1-B cards | in progress |
| P2-C | Extend installed-state diagnostics; share source reasons and next actions with CLI and Playground | offline by default; independent signature/freshness/completeness; healthy/expired/corrupt/missing/bad-signature/scope/partial-refresh/transport cases | accepted runtime contract; explicit refresh history | in progress |
| P3-A | Freeze profiles and five-repeat baseline before optimizing one or two observed bottlenecks | target exceeds recorded noise; raw values/median/range; trust/context/budget/parser/file invalidation; no evidence or output regression | fixed P2-B contract; stable profile inputs | awaiting profile selection |
| P3-B | Extract transport address policy, cache identity, bounded download and cleanup | mechanical commits separated; preserved exception/context/redirect/size/resource contracts; relevant regression suite | accepted Core baseline | in progress |

## Delivery order

1. Wave 1 preserves accepted audit source and publishes it through the ordinary
   tag workflows. Never use an Actions candidate digest as a release digest.
2. Independent PRs implement the knowledge, applicability, diagnostics and Core
   blocks. Each PR records its exact base, tests and retained failures.
3. Independent review precedes integration. Align the Core gitlink, manifests,
   Skill and npm locks only with accepted source and observed bytes.
4. Wave 2 repeats the mandatory gates on its actual inputs, publishes accepted
   versions/data, and reads back the ordinary installation. A new typed data
   edition is reader-first; supported legacy editions remain unchanged.

Do not reduce cohorts or native matrices after a failure. Record environment,
product, transport, cancellation, BLOCKED and UNKNOWN separately. MCP #53 and
Vite/Vue #156 retain their historical outcomes without new relevant evidence.

## Initial publication boundary

On 2026-12-10, both new component tags were absent. The GitHub connector can
create code/PRs but does not expose annotated-tag creation; shell Git can fetch
but its push dry run reports missing authentication. No credentials or global
configuration were changed. The accepted tag targets and commands were handed
to the owner while independent implementation continues. Browser access to the
ordinary workflow dispatch UI is available. Tag creation is the only requested
external operation at this point; this record is not a blanket GO.

All meaningful code and receipts are committed to the public DepLoom
repositories or retained as hash-manifested CI artifacts. Final results replace
this initial matrix with distinct source, candidate, component, npm and installed
readback states and exact artifact retention information.
