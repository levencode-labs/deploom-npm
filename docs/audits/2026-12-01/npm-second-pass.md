# npm independent second pass — 2026-12-01

Baseline: `99325c468bc8c526ee79cb97d42031c1ea19cafc`.
This checkpoint records source corrections and local evidence. It does not
claim that the public CLI 0.2.31 contains these corrections.

## Confirmed defects and corrections

| ID | Priority | Observed behavior | Correction |
| --- | --- | --- | --- |
| NPM01 | P2 | Sending SIGTERM directly to the POSIX Node launcher terminated that launcher while its owned runtime remained alive. SIGINT behaved likewise. | Forward SIGINT/SIGTERM, retain the launcher until the child exits, and remove its lease. A child that ignores shutdown is killed after a five-second grace period. Signal exit codes remain explicit. |
| NPM02 | P2 | If renaming the starting lease failed after a successful spawn, the runtime continued running and the starting lease remained. Independent review reproduced this with EACCES. | Failed lease registration now terminates and waits for the owned runtime, removes staging state and returns the original startup failure. |
| NPM03 | P2 | POSIX installed diagnostics parsed the MCP version from the hash lock but omitted its wheel digest. An observed different installed archive could therefore escape the mismatch check already applied to Windows manifests. A present malformed lock silently became missing metadata. | Capture and check the exact SHA-256 for POSIX as well. A present lock with a malformed, missing or duplicate MCP entry fails closed before invoking the runtime. Missing installer metadata still remains explicitly unavailable. |
| NPM04 | P3 | The priority document reported 21/30 even though retained uuid, i18next and Babel evidence satisfied its existing adjacent-major rule. It also proposed establishing a TypeScript boundary that already had a retained typecheck. | Reconcile the source milestone to 24/30: 22 packages with fixture-behavior/typecheck and two with module-load only. Record the six remaining exact-major gaps and preserve the limits of each evidence level. |

The launcher tests prove native POSIX behavior for a directly signalled Node
process. They do not prove Windows TerminateProcess recovery or termination of
arbitrary descendants. MCP's own process-tree ownership remains a separate
contract. The forced-stop regression waits for the real grace period; it does
not replace the timer with a mocked implementation.

## Public cache incident diagnosis

The prior main push retained these observations:

- [Published cache run 46517479612](https://github.com/levencode-labs/deploom-npm/actions/runs/46517479612)
  failed because the conditional OSV pointer request returned 200 rather than
  the required empty 304. The old diagnostic did not record enough information
  to distinguish a changed representation from ignored conditional headers.
- [Windows job 142191539153](https://github.com/levencode-labs/deploom-npm/actions/runs/46515815844/job/142191539153)
  failed while retrieving an OSV release manifest with HTTP 618 `jwt:expired`.
  The separate MCP correction implements a bounded retry for that exact
  trusted release-redirect failure; this npm change does not replace the
  installed runtime transport with a test shim.
- [Native package run 46515815962](https://github.com/levencode-labs/deploom-npm/actions/runs/46515815962)
  passed both Linux jobs and had a cancelled macOS job. Its log was unavailable
  through the retained artifact endpoint. No product root cause is asserted.

The conditional probe now records bounded, redacted comparisons of body
digests and ETag equality on failure. Cold installed transport errors retain
the resource class, status and hashed ETags. The strict 304 requirement,
two-client comparison, signature checks and full platform matrix are intact.
An independent live read during this audit returned 200 followed by an empty
304; that observation does not explain the earlier failure by itself.

## Local verification

Environment: Linux, Node 24.22.3 and CPython 3.13.5.

- Full Node suite: 38 passed, zero failures or skips.
- Public probe unit tests: 4 passed, including nonempty 304, HTTP 503,
  unchanged/changed 200 responses and oversized response refusal.
- Original launcher plus the new signal regressions failed before the fix;
  the runtime was independently observed alive after launcher SIGTERM.
- Original installed diagnostic code failed both POSIX wheel-digest cases and
  all three malformed-lock controls. The focused before/after run was 11/20
  passing before and 20/20 after, before adding the independent lease/grace
  regressions.
- Independent review reproduced the lease failure, verified its correction
  and added the stubborn-runtime grace-period regression.
- Coverage-map validation and retained evidence-manifest checks passed; the
  corpus and its evidence scopes were not rewritten to improve counts.

The full native package and security workflows must qualify the published
PR head. Source merge, native archive qualification, release publication and
ordinary installed release acceptance remain distinct states.

## Knowledge priorities

The prepared corpus has 1,532 records for 697 packages: 228 fixture-behavior,
124 module-load, 27 typecheck, 70 source-inspection and 1,083
source-pinned-metadata. These counts describe the evidence, not compatibility
of arbitrary projects. 472 packages currently have metadata-only evidence;
113 packages have at least one fixture-behavior record.

The remaining six gaps in the original frontend adjacent-major milestone are
Vue, Angular, React Testing Library, the Vite React plugin, react-i18next and
webpack. Existing minor/patch fixtures or Angular 18→19 evidence do not satisfy
the separately pinned major boundaries in that index. Prefer exact recipient
fixtures for React Testing Library and the Vite React plugin next, then broaden
browser, Windows and package-manager evidence without changing the original
acceptance matrix after a failure.
