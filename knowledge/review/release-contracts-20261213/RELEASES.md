# Exact public release declarations

The input is the 288-case public working set in [training.jsonl](../receiving-20261213/training.jsonl).
The selection and the generator need no receiving evaluation inputs. Each row of
[contracts.json](../../../fixtures/receiving-contracts-20261213/contracts.json) identifies the
owning package, exact source and target, originating case IDs, property, dependency, both
values and optionality on both sides. Release keys link to tarball SRI, root manifest
SHA-256 and retained fields. A null before-value means the field was absent.

[replay.py](../../../fixtures/receiving-contracts-20261213/replay.py) contains the selection
policy, including per-package limits and which relationship to inspect. It ranks exact
pairs by occurrence count, then descending stable target and source versions. It restricts
Node typings to major 18 or later and TypeScript targets to 6.0.3 or 7.0.2. The sample
contains 207 individual dependency changes across 119 working scenarios and 19 packages.
Counts below are unique selected transitions.

| Area | Count |
| --- | ---: |
| Build and PWA | 30 |
| Testing | 25 |
| React and routing | 23 |
| Node and workspaces | 21 |
| CSS | 18 |
| Storybook | 17 |
| TypeScript | 12 |
| Lint | 12 |

Of 158 transitions, 84 are patch, 53 minor and 21 major. We inspected 110 dependencies,
42 peers and 6 Node engine declarations. In 105 rows the value or optionality changes.
In 53 the same constraint still holds on that one edge. The recipient must check other
consumers before keeping a version. There are 136 previously uncovered transitions in
the 1,618-record comparison. Overlap with earlier guidance earns no additional credit
for a duplicate decision.

## Scope

A positive result authorizes comparison against the exact release declaration. For
example, the optional Vitest coverage provider can remain absent when unused. When
enabled, the recipient can compare its provider with the exact peer and run the named
coverage check. A separate check is needed for the provider actually loaded by the
workspace. A positive declaration result never asserts runtime, peer, install, lockfile
or project compatibility. A satisfied peer range alone cannot establish that React and
its renderer load together.

The same published manifest applies across npm, pnpm, Yarn Classic, Berry with
node_modules and Berry with PnP. The v4 condition requires an observed supported
profile. The reader also checks exact transition, manager and locked source ownership.
An unobserved lock or unresolved Berry mode calls for more evidence. A conflicting
manager or locked source rejects the recommendation. Manager-specific installation
evidence remains separate. The scope is `source-pinned-metadata`. The publisher keeps
`archiveStatus` and `projectStatus` at `UNKNOWN`. No installation or lifecycle script
is run by the release replay.

## Reproduction

Use a full Git checkout with the evidence commits available, Node 24.24.0 and a
Python environment with the published deploom-mcp 0.2.38 and semantic-version.
From the repository root, use the following checks. Only the live replay needs
anonymous public npm access. It verifies exact name, version, URL, SHA-512 archive
integrity, manifest hash and agreement with the registry for the selected fields.
It checks 204 release archives in memory.

```sh
python fixtures/receiving-contracts-20261213/replay.py --live
node --test test/receiver-contracts-20261213.test.cjs
python knowledge/review/release-contracts-20261213/test_prepare.py
```

The Node check exercises 474 fixture mutations. The installed reader unit tests
exercise 158 records across five synthetic observed profiles, with mismatches,
missing facts, overrides, unresolved Berry mode and major-line candidates. These
checks do not count toward independent receiving scores.

For the original preview run, use the 1,551-record r111 checkout at evidence commit
`3e5a7f8be80900bd918699d4e3770d0b2501485a` with this directory available. Use empty
output paths. The first two commands reconstruct the 1,618-record base. The final
command generates staging inputs only.

```sh
python knowledge/review/receiving-20261213/prepare_candidate.py \
  --source 10fd81e808095be3f24029022143d8637c744b08 --output ../first
python knowledge/review/receiving-engines-20261213/prepare.py \
  --source 132cd135872ccaac7d3232bb1dfb6dfa79fa6166 --base ../first --output ../second
python knowledge/review/release-contracts-20261213/prepare.py \
  --source 3e5a7f8be80900bd918699d4e3770d0b2501485a --base ../second --output ../preview
```

The original base v2 SHA-256 is `3d5e6326bfbf33c878d892f248e9031301027c0a61d68e015878879610f83304`.
The preview has 1,776 records, 1,730 unique exact transitions and 210 unique
same-major transitions. All three editions fit the 4,000,000-byte corpus budget.
The table reports the publisher's unsigned corpus bytes before sharding.

| Edition | Bytes | SHA-256 |
| --- | ---: | --- |
| v2 | 3,163,904 | `5af22e17bd7b78f2c498c9332e5a5e18b8925a6987e17931f73d7294d96e1c4e` |
| v3 | 2,884,125 | `2b66c77e139400b6958265ffe9e4285f745518bfc0d82a2db55b4fa874447b57` |
| v4 | 2,953,693 | `d27f3ad49de1b1542510b82234117fda4cbbaa6fb5e60abfb5b48c69afeab0f4` |

Publishing requires reviewed evidence on trusted main, regenerated coverage,
independent checks with the installed client, release signatures and readback.
