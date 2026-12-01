# Codex 0.165.0 Linux x64 nested sandbox policy

The previous production probe used Docker Engine 28.0.4 (server Git
`6430e49`), runc, Linux `6.8.0-1073-azure`, builtin seccomp and enforcing
`docker-default`. The two policies below are for that Moby version on the
existing disposable Ubuntu production runner. The synthetic and grader steps
keep Docker's defaults. Their permissions and the outer Docker mounts,
network mode, capability drop, no-new-privileges, and resource limits are
independent gates.

## Sources and scope

- [Moby 28.0.4 seccomp JSON](https://github.com/moby/moby/blob/v28.0.4/profiles/seccomp/default.json),
  Git blob `c4d91109c3a5b9be1a89d8fc8b0e820c9558c365`,
  SHA-256 `9c1025c88ccaa517b648da571961838744ea2137f176bfe6a48b21294cae9c76`.
  [Built-in rules](https://github.com/moby/moby/blob/v28.0.4/profiles/seccomp/default_linux.go).
- [Moby 28.0.4 AppArmor template](https://github.com/moby/moby/blob/v28.0.4/profiles/apparmor/template.go),
  Git blob `8dbc1b6102880d6ee2ad6896c68b3074510c24bb`.
  Both Moby policies are derived from code under [Apache-2.0](https://github.com/moby/moby/blob/v28.0.4/LICENSE).
- [Codex 0.165.0 launcher](https://github.com/openai/codex/blob/rust-v0.165.0/codex-rs/linux-sandbox/src/bwrap.rs#L350),
  [bundled bubblewrap](https://github.com/openai/codex/blob/rust-v0.165.0/codex-rs/vendor/bubblewrap/bubblewrap.c#L3280),
  and [bind remount code](https://github.com/openai/codex/blob/rust-v0.165.0/codex-rs/vendor/bubblewrap/bind-mount.c#L450).
- [AppArmor 3.0 syntax](https://apparmor.net/man/3.0/apparmor.d/) and
  [upstream Codex Security policy design](https://github.com/openai/codex-security/blob/81e1062836ef51bdde64749bdeae4266688459b8/docker/codex-security.apparmor).
  This profile uses pathname rules compatible with AppArmor 3.0 and requires
  compilation on the actual kernel. The upstream Codex Security ABI 4.0
  profile has a different scope.

## Seccomp additions

All Moby syscall rules and the default EPERM are preserved. The architecture
map is restricted to native x86-64 because the predicates were reviewed for
that syscall ABI. Moby's ordinary non-namespace clone and clone3 ENOSYS
behaviour are preserved on that ABI.

| Call | Approved arguments and reason |
| --- | --- |
| `clone` | Arg 0 `0x78020011` creates a new mount/user/PID/network/IPC set and signals SIGCHLD. |
| `unshare` | Arg 0 `0x10000000` creates the second user namespace after setting up devpts. |
| `mount` | Arg 3 exact flags for recursive slave/private propagation, the staging root's magic-prefixed recursive bind, bind/rbind, tmpfs, proc and devpts. |
| `mount` | Bind remount requires BIND, REMOUNT, SILENT and NOSUID, and only the other inherited flags read by bubblewrap: RDONLY, NODEV, NOEXEC, NOATIME, NODIRATIME and RELATIME. |
| `pivot_root` | Switch to the staged root, then its `newroot` tree. Seccomp cannot read pathname pointers, so AppArmor restricts both paths. |
| `umount2` | Arg 1 `2` detaches the old root at either pivot, with target restrictions in AppArmor. |

The default filters for CLONE_NEWUTS, CLONE_NEWCGROUP, `setns`, the modern
mount API, `bpf` and kernel module operations keep their original effect
under cap-drop ALL. Mount flag predicates establish neither the filesystem
type nor the target path. AppArmor mediates those separately.

## AppArmor changes

The named enforcing policy preserves Docker's file, network, capability,
proc/sys, same-profile ptrace and signal rules for this unconfined Docker
daemon. It permits specific tmpfs/proc/devpts staging paths, including Codex's
socket mask and missing protected directories. The listed bind pairs keep
the same path relative to the old and new roots. They cover the root mount,
workspace, cache and tmp, their four protected metadata names, the private
mount-target registry for runner UID 1001 and six standard devices. The four proc cover mounts
are paired individually. The policy also permits bind remounts within the
staged root, staging and propagation changes, and both pivots and detachments. Mount changes happen inside the Linux mount namespace. Kernel
capability checks and locked inherited mounts still apply. The actual probe
is required to prove preservation of the outer boundary and native sandbox.

The CI wrapper hashes the two profiles, compiles AppArmor without loading it,
loads exactly that image under a dedicated name, verifies enforce mode,
and removes it after the probe's Docker containers are absent. An unknown
Docker cleanup keeps the profile loaded until the disposable runner exits
and fails the job. No old profile is replaced.

The pinned CLI runs a :minimal preflight before mounting proc. Its platform
binds are limited to bin, etc, lib, lib64 and usr in this image. Allowing
those five same-path mounts lets the preflight reach the kernel's proc
decision. Docker can refuse a fresh proc while the native CLI still proceeds
with its inherited masked proc under the same sandbox. The separate bind
controls use that inherited proc to exercise only the mount pairs.

The credential-free probe qualifies these mounts on a disposable runner.
Record the compiled policy identity and verify that it is enforcing on the
authorized host before any paid execution.
