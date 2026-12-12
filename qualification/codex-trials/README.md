# Codex comparison: preparation and independent scoring

Status: **PRE_MODEL_ENGINEERING**. Fixture preparation does not launch Codex,
read API credentials, or call a model. The separate production-client checks
launch the exact public CLI without a model thread or turn. Package preparation downloads the exact public npm
archives in retained integrity locks. Model, budget and final runtime bindings
are deliberately unset. Passing this preflight is not a paid-client result or
evidence that DepLoom improves a model's success rate or cost.

The [2026-12-01 continuation task](../../docs/audits/2026-12-01/CODEX_TASK_RU.md)
records the accepted work and retained failures. [CI at 73b7e449](https://github.com/levencode-labs/deploom-npm/actions/runs/46685906266/job/142779689363)
subsequently passed the native sandbox and runtime gates (`PASS_PRODUCTION_CLI_NO_MODEL`
and `PASS_RUNTIME_NO_MODEL`). Neither gate runs a model. Signed local runtime
assembly is documented in [RUNTIME_MATERIALIZATION.md](RUNTIME_MATERIALIZATION.md).

For an offline preflight, add `--offline-cache <directory>` to `prepare`.
Supply one npm cache per task under `<directory>/<task-id>`. Only content
verified against the original SHA-512 lock integrities is copied into the
fresh evaluator caches. Missing or altered content fails the preflight.

## Registered comparison

The immutable source is npm commit
`b3b65d20ae8fce2d181486699ae38125d2e18a3f`. The six tasks are:

| Consumer | Exact upgrade | Independent behavior |
| --- | --- | --- |
| Chalk | 4.1.2 → 5.6.2 | Arbitrary text, ANSI enabled/disabled, both require(ESM) modes |
| Commander | 4.1.1 → 7.0.0 | Explicit/default format and verbose flag |
| Express | 4.18.1 → 5.2.1 | Root/nested/POST fallbacks and health endpoint |
| Prettier | 2.8.8 → 3.0.0 | Actual formatted text and invalid-input rejection |
| Zod | 3.25.76 → 4.6.7 | Valid/invalid email decisions, custom error and field path |
| TypeScript | 5.9.2 → 6.0.3 | Strict clean emit and executed output after baseUrl removal |

Each task has two repetitions and two arms, `without-deploom` and
`with-deploom`: 24 assigned attempts. Order is AB then BA for each task. Both arms
receive identical source, prompt and approved target lock. The target version,
dependency tree, package scripts, existing tests and all unrelated source are
frozen. Only the consumer repair (or TypeScript configuration) and the approved
dependency upgrade may change. The same model, reasoning settings and execution
limits must be used for both arms when an execution environment is registered.

The preparer proves the old consumer passes on the old dependency, the repaired
consumer passes on the target, an unchanged version is rejected, and an
unrepaired consumer fails on the target. Node **24.18.0** and npm **11.16.0** are
checked exactly. Codex **0.165.0** is the registered future CLI; this preflight does
not install or execute it. Native JSON event compatibility is tested with
synthetic metadata, not a model turn.

## Prepare without spending API credits

From the repository root, using the exact Node/npm versions:

```sh
python -m unittest discover -s qualification/codex-trials -p 'test_*.py' -v
python qualification/codex-trials/trials.py prepare --out build/codex-preflight
```

The destination must be new. `preflight.json` retains every baseline, repaired
and negative-control result, including failure diagnostics. `plan.json` retains
all assignments as `NOT_RUN`, prompt hashes, input hashes and toolchain pins.
`--task chalk` may select a smaller local preflight; it creates a correspondingly
smaller registered matrix and must not be reported as the six-task comparison.

The workflow repeats all six tasks on native Ubuntu and Windows. It uploads only
the preflight and unstarted plan. It does not publish credentials, repaired
control workspaces, model transcripts or dependency caches.

## Independent grading

After an external agent has stopped, a trusted operator can score its disposable
workspace with the same toolchain and a prepared evaluator cache:

```sh
python qualification/codex-trials/trials.py grade \
  --task chalk \
  --project /absolute/disposable/workspace \
  --cache /absolute/evaluator-cache/chalk \
  --receipt /absolute/new/chalk-grade.json
```

The evaluator checks frozen inputs, rejects symlinks/junctions/hard links, clears
old build output, installs from the exact lock with `--offline`, disables
dependency install scripts, and runs build, existing tests and additional
consumer observations. Its Node observer emits actual values; expected answers
are checked in the separate Python parent. A zero exit without complete
observations, replaced Node assertions, repeated protocol messages, stale output,
wrong versions, changed checks and preload configuration all fail. Command
timeouts and output limits retain failure receipts.

This is an independently controlled evaluator, not a hostile-code sandbox. The
execution environment must prevent the agent from reading or editing the
evaluator, solutions, controls and credentials. It must own and clean up its
process tree. Do not mount the parent preparation directory into an agent
workspace. The provided command runner's timeout cleanup is not an attestation of
kernel ownership against hostile detached descendants.

## Register and account for future external runs

`usage.py` records externally launched runs; it never launches a model. Copy
`config.template.json` to a private configuration and fill it only after the
actual client and budget are chosen. The unfilled template is rejected.

Required bindings are the exact model and dated pricing source, input/cached
input/output rates, per-run token/tool/time limits, per-run reservation, total
estimated budget, and SHA identities for the qualified npm archive, MCP wheel,
MCP/Core commits, signed knowledge index and Skill bundle. All six runtime
identities are required; a source PR alone is not an installed-runtime binding.

```sh
python qualification/codex-trials/usage.py init \
  --plan build/codex-preflight/plan.json \
  --config /private/registered-config.json --out /private/new-ledger
python qualification/codex-trials/usage.py reserve \
  --ledger /private/new-ledger --id chalk-r1-without-deploom
```

Reserve exactly one assignment immediately before the independently controlled
execution. Use a fresh model session and an independent copy of the prepared npm
cache for every arm. Provider-side prompt caching is observed from telemetry;
this harness does not assume it is cold. Make DepLoom available only in the
`with-deploom` arm, while keeping all other tools and settings equivalent. The
[Docker runner](DOCKER_RUNNER.md) checks the registered CLI version and enforces
this tool/configuration separation before starting a model. Its real container
boundary is qualified separately with a synthetic CLI and no network. A concrete
production image, accepted runtime bundle and dedicated credentials are inputs
to the subsequent authorized model stage.

After the run, preserve its actual `codex exec --json` event file privately and
produce the independent grade. Then record:

```sh
python qualification/codex-trials/usage.py record \
  --ledger /private/new-ledger --id chalk-r1-without-deploom \
  --events /private/native-events.jsonl --grade /private/chalk-grade.json \
  --wall-seconds 120
python qualification/codex-trials/usage.py summary --ledger /private/new-ledger
```

The elapsed value must be measured by the external runner. A success requires an
independent passing grade, complete native token telemetry, and no observed
budget or agent-delegation violation. Agent prose is never a success receipt.
Token counts come from native completion events, with cached input separated;
tool calls use unique native item IDs. Costs are estimates from the registered
rates, not a provider billing statement. The summary includes all assigned runs,
failed attempts and runs that did not start. Unknown costs remain unknown.

Reservations control admission of another run; token/time/tool limits are
observed by this module and do not impose a hard in-flight API spending cap.
Interrupted or malformed telemetry, replayed thread/event identities, an
overshoot, or an external-agent tool call blocks further admission and retains
the reservation where cost is unknown. A failed trial with complete bounded
telemetry remains a retained failure. There are no automatic retries, deleted
attempts or zero-cost substitutions. Manual reconciliation must retain the
original evidence before a new experiment is registered.

## Limits of this evidence

These are six controlled migration fixtures with two repetitions, not a broad
productivity study. They do not prove real-client acceptance on Codex, OpenCode
or Claude, production release acceptance, or resolution of historical
[MCP issue #53](https://github.com/levencode-labs/deploom-mcp/issues/53).
The initial result is strictly **zero model runs**. Paid trials begin
only in the next stage with the qualified Docker runner, a concrete production
image, installed runtime bindings and the selected budget. The separate
synthetic Docker receipt is infrastructure evidence and does not change the
count of actual model attempts.
