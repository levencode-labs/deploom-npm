# Receiving lock probes, 13 December 2026

These reduced projects exercise selected version pairs from the public training
commits. The five installation profiles are separate. Several upstream changes
share a fixture for economy. This does not establish that those changes depend
on one another. None of these projects is a held-out scoring case.

## Reproduce

Use a Linux x64 host, Node.js 24.24.0 and Python 3.12. Manager executables must
resolve to npm 11.21.3, pnpm 10.26.1, Yarn Classic 1.22.22 and Yarn Berry 4.12.0.
Use the environment variables below to select local executables if needed.
The commands run from this directory, create clean temporary working trees,
disable lifecycle scripts, and may fetch public packages from npm. They do
not change a global package-manager configuration.

```sh
export DEPLOOM_NPM_11=/path/to/npm
export DEPLOOM_PNPM_10=/path/to/pnpm
export DEPLOOM_YARN_CLASSIC=/path/to/yarn-classic
export DEPLOOM_YARN_BERRY=/path/to/yarn-berry
python replay.py
python peer_matrix.py
```

`replay.py` checks the hosts and versions, installs the two arms of each sibling
fixture with frozen or immutable locks, runs the probes, compares all retained
inputs after the run, then compares the structured observation to the recorded
receipt. Use `--profile yarn-pnp` for one profile. `peer_matrix.py` contrasts
a held React 19.3.0 provider under React DOM 19.3.1 with a 19.3.1 pair. A manager
that rejected the incompatible combination has no positive lock for that arm.
The rejection is replayed with the same exact declarations. Successful installs
use retained frozen locks. All SSR assertions run against the installed tree.

The retained records include each source commit, version tuple, input hash,
manager flags, peer observations and named check. The Vite production library
probe inspects the bundle in memory. The Workbox probe tests the message
channel against a mock worker and makes no offline/PWA browser claim. The
Storybook interaction uses its test API and does not exercise the whole UI.
TypeScript checks a valid Node Buffer signature and the TS2322 diagnostic.
npm separately verifies the symlink and provider resolved from a workspace.
Yarn PnP checks navigation in a memory router with React 18.2.0 and blocks a
transitive import. The per-version controls exercise evidence validation.
They do not count as installed MCP negative-control responses.

## Acquisition observations

- A connection reset interrupted initial Berry dependency resolution. Repeating
  with the same declarations and lower network concurrency succeeded.
- An initial Vite fixture used a virtual library entry that resolved differently
  from a bare Rollup ID. Both arms now use the same temporary source file.
- The first replay used a helper environment variable with a reserved Yarn
  prefix. Berry rejected the unknown option. The replay now uses DEPLOOM
  variables, keeping the package-manager configuration separate.
- Both Storybook versions trigger a Berry peer warning. The receipt records the
  unresolved provider. The interaction and SSR assertions have narrower scope
  than a full dependency-tree verification.

## Renderer diagnosis

The five aligned arms rendered the expected HTML. The mismatched arms gave
different signals on the tested host.

| Profile | React 19.3.0 with React DOM 19.3.1 | Decisive observation |
| --- | --- | --- |
| npm 11.21.3 | Strict resolution failed | ERESOLVE |
| pnpm 10.26.1 | Strict resolution failed and wrote a lock | ERR_PNPM_PEER_DEP_ISSUES |
| Yarn Classic 1.22.22 | Installation succeeded with an incorrect-peer warning | SSR failed |
| Yarn Berry 4.12.0, node_modules | Installation succeeded with YN0060 | SSR failed |
| Yarn Berry 4.12.0, PnP | Installation succeeded with YN0060 | SSR failed |

On a fresh copy of the pnpm lock left by the failed strict resolution, the
frozen strict installation finished successfully. Loading the server renderer
then failed with an incompatible-version error. Check the effective React and
renderer versions in the consuming workspace. Run the SSR assertion even if
the frozen install succeeds. See [the exact commands, hashes and results](peers/summary.json).

`python verify_evidence.py` rechecks the fixture bindings and held inputs locally.
It reads only the frozen training sample, observations and retained inputs.
