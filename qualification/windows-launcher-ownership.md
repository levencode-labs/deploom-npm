# Windows launcher ownership before Codex trials

The Windows profile launcher previously started the embedded Python runtime
with inherited stdio and tracked its PID in a lease. Its JavaScript signal
handlers could not run when Windows terminated the Node launcher abruptly.
The runtime and its descendants had no launcher-owned kernel lifetime boundary.

## Implementation

`windows-runtime-guard.py` runs in the embedded interpreter before MCP imports.
It checks that the supplied launcher PID is its actual parent, opens that
process with only duplication/query/synchronization rights, checks creation
order and requires that process to remain live. It then creates an unnamed
Job Object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, assigns its own process,
and duplicates a non-inheritable Job Object handle into the Node launcher.
The bootstrap closes its local copy. The last handle now belongs to Node.

Closing Node, including `TerminateProcess`/`SIGKILL`, closes that handle in the
kernel and stops the runtime and inherited descendants. Descendants cannot
keep the job alive by inheriting a spare handle. No subprocess code executes
before the assignment, and an ownership setup error refuses startup. Nested
jobs remain available for MCP's existing subprocess ownership mechanism.

Setup atomically installs the guard next to the profile's `launch.cjs` before
activating that launcher. POSIX launch arguments and existing signal handling
remain unchanged. Normal runtime exit still lets Node remove the running lease.
Abrupt Node death leaves a dead-PID lease for the existing conservative version
collector; that file is not evidence that the process is still alive.

## Native acceptance

The independent `Native Windows launcher ownership` workflow and the full
Windows package workflow run `ci/verify-launcher-windows.cjs`. A test copies the
checksum-locked embedded interpreter and substitutes synthetic MCP entrypoints
only inside that disposable copy. The exact launcher and guard remain unchanged.
The four required observations are:

1. Reproduce surviving worker and grandchild processes after killing the exact
   historical launcher from commit
   `b3b65d20ae8fce2d181486699ae38125d2e18a3f`. Record whether the direct runtime
   also survived and whether it observed stdin EOF; its continued existence is
   not required to demonstrate orphaned descendants.
2. Kill the corrected launcher abruptly and require all three owned processes
   to stop while an unrelated process remains alive; inherited stdio must have
   completed a round trip before the stop.
3. Exit the runtime normally and require descendant cleanup, a zero launcher
   exit status and removal of the running lease.
4. Refuse an unrelated process ID as the owner without terminating that process.

`windows-launcher-ownership.json` records the source commit, original launcher
commit/hash, corrected launcher/guard hashes, exact interpreter hash and each
observed result. The test artifact is retained even after a failure. The
standalone workflow qualifies the ownership mechanism; the full package job
separately checks real MCP installation and client protocol behavior. A committed
checker is not a native PASS receipt and no paid model invocation is involved.

## First native attempt retained

[Run 46620160211](https://github.com/levencode-labs/deploom-npm/actions/runs/46620160211),
job `142547478384`, checked source
`858e062257f24a2b57eacec8b42ed70721212ca3` and failed before exercising the corrected
launcher: the original negative control required all three Python processes to
remain alive. The unchanged artifact receipt is retained in
`windows-launcher-ownership/first-native-failure.json` (SHA-256
`0f546533f035700b2dac23075b2cb21c0a88ef827d3be433d51df38f6ea9a4a6`). It was downloaded
from artifact `15472606984`; the complete artifact ZIP has SHA-256
`0a5f709a4871cbca60ac1e85eed759f44da023bf6faec5531b5cbfc9f4625129`.

That first receipt has no per-process observations, so it does not establish
which process exited or why. The fixture's direct runtime reads stdin until EOF;
Node's pipe cleanup can therefore end that process while independent descendants
remain. The revised control records each process and the runtime's observed exit
reason, and requires both worker and grandchild to survive before explicit test
cleanup. The corrected-launcher check still requires all three processes dead
and the unrelated process alive. A fresh native run must establish these facts.

## References

- [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
- [AssignProcessToJobObject](https://learn.microsoft.com/en-us/windows/win32/api/jobapi2/nf-jobapi2-assignprocesstojobobject)
- [DuplicateHandle](https://learn.microsoft.com/en-us/windows/win32/api/handleapi/nf-handleapi-duplicatehandle)
- [GetProcessTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes)
- [Process access rights](https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights)
