# Controlled Docker execution

`docker_runner.py` supplies the external execution orchestration. Registration,
runtime sealing and the CI probe make **zero model requests**. Real execution is
disabled unless the operator supplies `--execute-paid-run`, a registered model
and budget, the exact production image and a dedicated private authentication
file. No credentials are looked up automatically.

The supported execution boundary is a local Linux Docker Engine, including Linux
containers reached through Docker Desktop. The actual CI qualification runs on
Ubuntu 22.04. A Windows host with Docker Desktop has not been independently
qualified by that Linux result; the original native Windows and Ubuntu fixture
matrix remains in place. There is no host-execution fallback when Docker is
missing. Remote Docker contexts and floating image tags are rejected.
Run the Linux qualification as a non-root host user with access to the local
Docker Engine. Root execution is refused; task/cache permissions are not relaxed
to world-writable as a workaround.

## What is isolated

Every attempt receives a fresh copy of the frozen task and its prepared npm
cache. A fresh temporary `HOME` and `CODEX_HOME` prevent reuse of host settings
and model sessions. The read-only installed DepLoom tree, the one configured MCP
server and the Skill are mounted only for `with-deploom`. That arm's PATH exposes
the sealed Python and `deploom-workspace` helper. Its MCP environment explicitly
selects the sealed records/OSV directories, private temporary state and
`DEPLOOM_MCP_LOCAL_CACHE_ONLY=1` / `DEPLOOM_MCP_MIGRATION_OFFLINE=1`; an empty home
directory cannot silently select an empty default cache. All other execution
settings remain the same for both arms. The registered AB/BA order is enforced.

The container has a read-only root filesystem, a non-root user, dropped Linux
capabilities, `no-new-privileges`, bounded memory/CPU/process counts, and no host
Docker socket. Only the disposable project/cache are writable host mounts.
Neither the trusted evaluator, its solutions, the source checkout nor the
ledger is mounted. Docker's actual mount and namespace configuration is checked
before starting the client. A deadline or output overflow forcibly removes the
owned container and verifies that it no longer exists. No unrelated container
is selected by a broad process-name or label cleanup.

**Grading also stays inside this boundary.** The trusted Python parent keeps
expected answers on the host. Each npm/build/test/Node observer command runs in
a fresh container with no network or credentials, an independent evaluator
cache and just the read-only Node observer. Untrusted repaired JavaScript never
executes as a host child through this runner. A missing cleanup receipt prevents
grading and blocks the next assignment.

This boundary is not a security certification against kernel or Docker Engine
vulnerabilities. Real client containers need API network access. The per-run
`auth.json` is mounted read-only for the outer Codex client. Its native sandbox
masks that path for child commands. Separate trusted processes in the outer
container, including the sealed stdio MCP server, share the container UID.
The no-model check uses an inert fixture to confirm local recognition by Codex
and a denied read by a sandboxed command. It retains the verdict and digests.

## Register exact inputs without starting Codex

First complete candidate package, wheel, signed knowledge and Skill
qualification. Prepare a dedicated runtime directory containing the
accepted public artifacts, their installed executable runtime, the complete
offline knowledge files and an extracted Skill with `SKILL.md`. Keep the old
fixture source commit unchanged: it freezes the comparison inputs, not the
version of DepLoom being measured.

Portable CPython distributions may contain legitimate internal aliases. Create
a link-free copy with a retained materialization receipt:

```sh
python qualification/codex-trials/docker_runner.py materialize-runtime \
  --source /private/accepted-runtime-source --out /private/qualified-runtime \
  --receipt /private/runtime-materialization.json
```

Only links resolving within that reviewed source root are materialized. Escapes,
cycles and non-file devices are rejected; hard links become independent files.
The original accepted source remains untouched. `pythonExecutable` and
`helperExecutable` must name runnable files in `/deploom`; the Python directory
must also contain the `python` alias used by the Skill. Rewrite staging-specific
entrypoint shebangs into reviewed relocatable wrappers before sealing.

Fill `runtime-metadata.template.json` from the accepted build receipts. Its six
bindings must equal the private usage configuration. Artifact paths are relative
to the runtime root; the fixed MCP executable must be inside `/deploom` and the
Skill directory must be inside the sealed tree. Seal and inspect it:

```sh
python qualification/codex-trials/docker_runner.py seal-runtime \
  --root /private/qualified-runtime --metadata /private/runtime-metadata.json
```

The resulting `runtime-manifest.json` binds every installed file and the three
artifact byte hashes (npm archive, MCP wheel and signed index). The Skill binding
is **the canonical inventory digest from its `contract.json`**, calculated by
the MCP `scripts/skill_integrity.py` contract. It is not a tar/gzip hash. The
contract and every canonical Skill file are verified separately. The MCP/Core source identities still derive from the
accepted build receipts; sealing files does not establish source provenance by
itself. There are no downloads or installs during sealing. The tree is checked
again before every attempt.

Build the authentication-free production image with the retained public inputs:

```sh
python qualification/codex-trials/production_image.py \
  --out build/new-production-client --archive-cache build/codex-client-archives
```

This Linux x64 recipe downloads only the exact wrapper and platform archives in
`codex-client-inputs.json`, verifies their npm SHA-512 integrity, SHA-256, byte
counts and package identities, and does not run npm lifecycle scripts. It
copies the exact native Node/npm, basic shell utilities, Git and their libraries
into `FROM scratch`; the bundled ripgrep comes from the pinned Codex archive.
`image-files.json` retains every file digest and `image-id` records the resulting
local content-addressed image. No host tools are mounted at execution time.
The executable paths are:

- `/usr/local/bin/node`: Node 24.18.0;
- `/usr/local/bin/npm`: npm 11.16.0;
- `/usr/local/bin/codex`: Codex CLI 0.165.0.

The helper labels the image `org.deploom.codex-trials=production` and checks the
actual CLI `--version`, `exec --help` and `sandbox --help`. Its native sandbox
probe proves that the workspace/cache remain writable while an otherwise
writable outside control is refused. No auth, prompt or model is involved.
Codex 0.165.0 requires a separate selector for this standalone command:
`codex sandbox --permission-profile trial-workspace --include-managed-config`.
The probe mounts the same readonly permissions configuration used by a paid
attempt. The `trial-workspace` profile extends the built-in `:workspace` policy
and explicitly adds `/workspace` and `/cache` as workspace roots. It denies
reads of `/codex/auth.json` while preserving the built-in temporary roots,
restricted network policy and protected paths. The retained `permissions.toml`
and its SHA-256 identify the policy used in qualification and registration.
Paid `exec` selects it with `-c default_permissions="trial-workspace"` and
`--strict-config`; it sets approval policy to `never`. It deliberately omits
legacy `--sandbox` and `--add-dir` overrides, because 0.165.0's `--sandbox`
selects the legacy policy path even when a named default profile is configured.
The versioned [configuration schema](https://github.com/openai/codex/blob/rust-v0.165.0/codex-rs/core/config.schema.json),
[permission resolution](https://github.com/openai/codex/blob/rust-v0.165.0/codex-rs/core/src/config/permissions.rs)
and [standalone sandbox implementation](https://github.com/openai/codex/blob/rust-v0.165.0/codex-rs/cli/src/debug_sandbox.rs)
define these settings; actual enforcement remains the native CI probe's gate.
An unavailable kernel sandbox is a qualification failure, never a reason to
disable the inner sandbox. Both experiment arms use the same qualified image.
Skill discovery is also checked with the real client's `initialize` and
`skills/list` protocol, without starting a thread or model turn. The official
user location is `/home/agent/.agents/skills/deploom-upgrade`; the enabled arm
must report this exact enabled user Skill, and the baseline must not discover it.
The protocol shapes were generated from the retained CLI itself. Runtime
readiness repeats discovery with the actual accepted Skill, not just the
synthetic discovery fixture used while building the image.

Fill `executor.template.json` with that ID, the runtime root, the generated
manifest's SHA-256 and one explicit reasoning level. Then register the existing
usage ledger and the executor:

```sh
python qualification/codex-trials/usage.py init \
  --plan /private/prepared/plan.json --config /private/registered-config.json \
  --out /private/new-ledger
python qualification/codex-trials/docker_runner.py register \
  --ledger /private/new-ledger --config /private/executor.json
```

Registration checks the image role/identity and runs `--version` commands
and the native no-model sandbox probe inside temporary network-disabled
containers. It binds Node/npm/Codex versions,
the plan, model configuration and installed runtime tree before a reservation.
The unfilled templates, a synthetic image or the locally installed version of
Codex cannot substitute for these inputs.

The installed runtime can also be qualified before choosing any model or budget:

```sh
python qualification/codex-trials/docker_runner.py check-runtime \
  --config /private/executor.json --out /private/runtime-readiness.json
```

This uses the actual installed wheel and embedded Core, checks the helper's
availability and `--help`, and reads all six registered migrations from the
explicit readonly SQLite records directory. The reader verifies signatures,
freshness and shard hashes with `mode=ro&immutable=1`; its `snapshotSha256`
identifies the raw signed index and is compared with the registered index hash.
The separate `sourceSha256` identifies the corpus. Empty, expired, mismatched or
fallback-only knowledge fails before a paid reservation. Readiness is repeated
before each real attempt so a snapshot cannot silently expire between runs.

## Execute only in the subsequently authorized model stage

```sh
python qualification/codex-trials/docker_runner.py run \
  --prepared /private/prepared --ledger /private/new-ledger \
  --id chalk-r1-without-deploom --out /private/attempts/chalk-r1-without-deploom \
  --execute-paid-run --auth-file /private/dedicated-codex-auth.json
```

Do not reserve the assignment manually first: the runner reserves it immediately
before its external execution. The destination must be new and separate from
trusted preparation/runtime/ledger directories. Private output retains native
events, stderr, container cleanup, independent grade and the recorded result.
An interrupted attempt retains its reservation and blocks another admission.
There are no automatic retries or substitutions for failed attempts.

Token costs are still estimates from the registered pricing. The runner enforces
the process deadline and output bound; token/tool limits are detected from native
telemetry. Neither a reservation nor termination is a hard provider spending
cap: an in-flight API request can incur a charge after the local client stops.
Unknown costs remain unknown. Synthetic JSON events prove accounting mechanics,
not compatibility with an actual paid model response or productivity gains.

## Actual no-model Docker qualification

```sh
python qualification/codex-trials/docker_probe.py --out build/new-docker-probe
```

This builds an image `FROM scratch` from the already pinned native Node/npm and
their Linux libraries and basic shell tools. The test-only CLI is explicitly labelled synthetic; no
Codex package, registry image, API credential or model is used. The host prepares
the retained lockfiles with their exact public npm archives;
execution and grading containers have no network. The probe exercises
both arms, independent grading, read-only runtime mounts, absence of the host
canary/evaluator/ledger/socket/credentials, the baseline without a runtime mount,
a detached-child deadline, preservation of an unrelated container, output
bounds and retained unknown-cost accounting. CI uploads only
`docker-probe.json`. A failed Docker probe remains a required failure; it cannot
be replaced with successful mocked unit tests.

The additional `Pinned production CLI without model calls` CI job exercises the
real public CLI through `production_image.py`. Its receipt proves client/tool
installation and the native sandbox boundary; it is not a completed model task.
