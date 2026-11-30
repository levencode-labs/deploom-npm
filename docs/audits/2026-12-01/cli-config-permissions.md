# Preserve private client settings during atomic updates

The December 1 repeat audit reproduced a POSIX permission regression in the
published CLI 0.2.31 and in source commit
`f2a69bf4cbf59972cc0b66bfe66f59178e8b28bf`. Updating an existing `0600` client
configuration under umask `0022` replaced it with a `0644` file. The rollback
journal also contains the previous and next configuration text, and new journals
used the process umask. These configurations can contain host credentials.
Actual access by another local user also requires traversal permission on the
parent directories; no real credentials were used in the reproduction.

`writeAtomic` now creates staging files and new configurations or journals with
mode `0600`. On POSIX it restores the original file's permission bits before the
atomic rename. New parent directories use mode `0700`; existing directory
permissions are unchanged. Rename failure still leaves the original bytes in
place and removes the temporary file.

## Verification

Node 24.22.3 on Linux, five focused regression cases:

- Preserve a private configuration in a parent directory with mode `0755`.
- Preserve existing mode `0640` when the process umask is `0077`.
- Keep new configuration and journal files at `0600` under umask `0000`.
- Keep newly created profile directories at `0700` without changing their parent.
- Retain the previous file and clean staging bytes after a failed rename.

The same five cases against the unchanged audited source produce four failures
and one pass. With the fix all five pass; the complete CLI Node suite passes
26 tests with no skips on Linux. The existing platform CI remains applicable.

This fix preserves POSIX permission bits. It does not claim Windows ACL parity
or infer the intended permissions of files previously changed by an older CLI.
The public npm release remains 0.2.31 until the coordinated release gates pass.
