# Native Codex namespace gate: preserved failure and bounded diagnosis

## Observed result

[Run 46657576624](https://github.com/levencode-labs/deploom-npm/actions/runs/46657576624)
at PR189 head `6abdeeeb0f55309dcb3d6771374dc3a9af9c58c3` passed the two native
consumer preflights and the synthetic Docker boundary. The production Codex
0.165.0 sandbox probe failed with exit 1 during bwrap namespace creation.
Its argument/profile parsing succeeded. No model was called; all 24 real
assignments remain NOT_RUN. The adjacent JSON preserves the exact artifact,
image, profile and output identities. Owned-container cleanup passed.

The error message does not establish which kernel/security layer denied the
operation. The original artifact lacks daemon version, effective seccomp profile
identity, host namespace probes and container LSM/capability observations.
Those missing facts must not be inferred from the generic bwrap diagnostic.

## Primary-source explanation, with its limits

Exact [Codex 0.165.0 bwrap construction](https://github.com/openai/codex/blob/rust-v0.165.0/codex-rs/linux-sandbox/src/bwrap.rs)
explicitly creates a user namespace and, by default, PID and IPC namespaces;
restricted networking adds a network namespace. Its filesystem boundary also
requires mount namespace operations. Retrieved source SHA-256:
`69a23ea16d525de5938c1fd47561c90d6047eb58f9864ca47749d696e5d9fa76`.

The [Moby reference seccomp profile at a0fa708](https://github.com/moby/profiles/blob/a0fa70805f742f7da15b367770d802ea2a86c68b/seccomp/default.json)
has default ERRNO action. Its CAP_SYS_ADMIN allow group includes clone,
clone3, unshare, mount, mount_setattr, move_mount, setns, umount/umount2 and
other operations. Without that capability, x86 clone is allowed only when its
namespace-mask bits (`0x7e020000`) are zero; clone3 receives ENOSYS. Unshare
has no unconditional allow rule. The reference profile SHA-256 is
`3320527d4568265ac97a077609b1bfd4cfd0d789eeb9239b7e094b1526675406`.
This is a plausible conflict with our `--cap-drop ALL`; it is **not proof that
this exact profile was loaded by the failed run's daemon**.

[Docker's seccomp documentation](https://docs.docker.com/engine/security/seccomp/)
describes the capability-dependent syscall filters. Its
[security overview](https://docs.docker.com/engine/security/)
also explains that capabilities and LSM restrictions are separate layers.
An EPERM result cannot uniquely identify seccomp. Kernel userns sysctls,
namespace quotas and AppArmor may also deny a request. Mount/pivot-root work
could reveal further restrictions after namespace creation succeeds.

## One safe diagnostic run

After the production failure, the workflow may run this command once against
the image already built by that same job:

```sh
python qualification/codex-trials/namespace_diagnostics.py \
  --image-id build/codex-production-client/image-id \
  --out build/codex-production-client/namespace-diagnostics
```

The helper compiles the reviewed C probe statically and records source, compiler
and binary SHA-256. It runs those exact binary bytes as the non-root host user
and through the unchanged `Docker.execute` boundary. The only new mount is the
diagnostic executable, readonly. No auth, evaluator, ledger, Docker socket or
host configuration is mounted. No sysctl or security policy is written.

Each namespace request runs in a bounded child that exits immediately. The
probe exercises clone user; clone user+mount; clone user+mount+PID+IPC+network;
the corresponding unshare primitives; clone3 user; and creation/close of a
NETLINK_ROUTE socket without binding or sending traffic. It performs no mount,
model, install or privileged operation. No-new-privileges is set in the host
probe process too. The host process group and container have bounded cleanup.

The receipt retains errno values, kernel release/architecture, selected userns
sysctls, LSM label, Seccomp/NoNewPrivs/capability fields, Docker version/security
options, inspected container boundary and cleanup. It excludes inherited
environment and daemon registry credentials. Failure, truncation or incomplete
cleanup stays DIAGNOSTIC_INCOMPLETE. Successful diagnostic collection never
means runtime acceptance and cannot unblock the paid ledger.

| Observation | Supported conclusion |
| --- | --- |
| Host primitive succeeds; same binary/primitive fails in same-kernel container | The container boundary adds a denial; seccomp versus LSM remains unassigned |
| Host userns primitive already fails | Host context is restricted; additional container restrictions remain possible |
| Docker kernel differs from host, as with Desktop | No direct same-kernel comparison is established |
| All tested primitives succeed | Namespace primitives are available; full Codex filesystem enforcement remains unproven |

The next review must map the retained daemon version to its actual built-in or
configured seccomp policy and inspect the captured LSM/sysctl facts. If those
still cannot attribute the denial, retain UNKNOWN and use an operator-reviewed
host audit trace. Do not iterate automatic reruns or policy changes.

## Separate proposal only: application-owned seccomp profile

No custom profile is implemented or selected by this patch. A possible future
proposal would derive from the **actual daemon's pinned default profile**, retain
all unrelated denials, and admit only reviewed namespace flag combinations on
the qualified architecture. It would keep non-root identity, cap-drop ALL,
no-new-privileges, readonly runtime, mount separation and the native outside-write
denial gate. Every allowed syscall and argument change needs its own retained
justification and regression control.

This is not automatically a narrow or equivalent boundary: seccomp cannot
inspect path strings through mount syscall pointers or assert that a caller has
already entered the intended private user namespace. User namespaces and mount
operations expose additional kernel attack surface even without host
CAP_SYS_ADMIN. LSM rules may remain incompatible. A separately managed Linux
VM with a supported nested-sandbox policy may be the better deployment choice.
Neither privileged mode, seccomp-unconfined, disabled sandboxing nor a legacy
Codex backend is a permitted fallback for this qualification.
