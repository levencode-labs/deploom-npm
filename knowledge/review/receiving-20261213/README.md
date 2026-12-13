# DepLoom public receiver study, 13 December 2026

**Evaluation candidate only.** Published v4 revision 111 remains the production reference. The test signature and experimental wheel have no release authority. The [frozen cohort](https://github.com/levencode-labs/deploom-npm/commit/e2d7210f6eca779cee4b38a3177c2df454543079) predates the new evidence. All 288 [training](training.jsonl) and 75 [test](holdout.jsonl) changes use actual first-parent revisions and lockfiles. The 51 and 40 projects are disjoint. Among the 363 commits, 249 were entirely within a major and 250 changed multiple direct packages. No private cohort is included.

## What changed

The signed baseline has 1,551 records and 1,535 distinct exact transitions, including one patch and 43 minor transitions. The proposal contains 1,614 records and 1,590 distinct transitions, including 23 patch and 67 minor transitions. Number of records advertising a manager family went from 1,542 to 1,553 for npm, 9 to 27 for pnpm and 6 to 40 for Yarn. A manager family alone never distinguishes the three Yarn modes. Only two existing v4 entries explicitly scoped their mode to Classic. The additional entries bind 11 npm, 18 pnpm, 4 Classic, 18 Berry node_modules and 12 PnP conditions.

The proposal adds [42 release-metadata peer checks](../../../fixtures/receiving-peers-20261213/peers.json) and [21 two-sided install fixture checks](../../../fixtures/receiving-lock-20261213/README.md). Sixteen exercise behavior and five exercise type checks. Twelve peer checks exclude holding a previously observed provider. The remaining 30 allow it on a single edge, subject to other consumers. The ten installed arms use five independent locks per side. The extra React matrix distinguishes a failed fresh resolution from an install of a pre-existing pnpm lock that succeeds and then fails during SSR. The Workbox message check does not establish offline navigation. The Storybook interaction does not qualify a full preview build.

| Area | Added | Training queries | Exact pair and manager family before | After |
| --- | ---: | ---: | ---: | ---: |
| React and routing | 20 | 111 | 0 | 20 |
| TypeScript | 2 | 68 | 1 | 4 |
| Build and PWA | 9 | 362 | 0 | 11 |
| Testing | 7 | 189 | 0 | 7 |
| Lint and format | 4 | 317 | 0 | 8 |
| Storybook | 10 | 76 | 0 | 10 |
| CSS | 8 | 178 | 2 | 10 |
| Node and workspaces | 3 | 93 | 0 | 4 |

The unit here is a classified direct dependency in a training commit. [Frequency and gap counts](proposal/manifest.json) include remaining gaps, notably Node declarations, ESLint and Babel Core. Retrieval alone proves neither applicability nor installation. The [seven worked examples](training-proof/README.md) compare both signed inputs with one installed wheel and check the target locks. They were selected from training and carry zero acceptance points.

## Independent recipient checks

See the [predeclared rubric](RUBRIC.md), [reconstruction](REPLAY.md), [baseline](before/results.json), [reader change only](final-r111/results.json) and [combined candidate](final-candidate/results.json). Each of the 75 calls uses a single batch of direct upgrades and only the base files. The independent parsers verify the before and after states for 285 changes. All six installed arms have matching stdio and handler payloads.

| Measure | Released MCP + r111 | Candidate MCP + r111 | Candidate MCP + proposed data |
| --- | ---: | ---: | ---: |
| At least one verified decision | 0/75 | 69/75 | 69/75 |
| Every component | 0/75 | 58/75 | 56/75 |
| Component decisions | 0/285 | 253/285 | 251/285 |
| npm, pnpm, Classic, Berry node_modules, PnP out of 15 each | 0, 0, 0, 0, 0 | 13, 15, 13, 15, 13 | 13, 15, 13, 15, 13 |
| Patch, minor, major | 0, 0, 0 | 12/15, 39/40, 18/20 | 12/15, 39/40, 18/20 |
| Joint, single | 0, 0 | 38/40, 31/35 | 38/40, 31/35 |

The data alone added zero useful cases. The four exact same-manager matches yielded two contradicted and two uncertain recommendations. The rubric withholds component credit on the two contradicted rows, reducing full coverage. All 251 credited decisions came from declaration and lock diagnostics, including 73 specific range edits and 178 compatible declarations. The six unserved cases comprise three absent-package and six missing-pair queries. Across all 285 components, 117 lack the package, 162 lack a transition, two differ by manager and four require applicability review. No project build success is implied.

The [same synthetic matrix](controls/matrix-v4.json) changed false positives from 4 to 0 among 110 contradictions. Unknown results rose from 21 to 22 out of 22 incomplete inputs. All five positive controls succeeded. Replay with the installed wheel and the [reader revision](https://github.com/levencode-labs/deploom-mcp/tree/aad655dd0c114e062d15a654ad23060c45d5a548) using `python scripts/measure_recipient_controls.py new-matrix.json` from that repository. The unreleased reader retains the package version label. Use [the wheel digest](controls/wheel4-check.json) to distinguish it. The repeatable Linux build used SOURCE_DATE_EPOCH=1797105694, Python 3.12.16, pip 26.2.2, setuptools 84.2.1, wheel 0.48.0 and `python -m pip wheel --no-build-isolation --no-index --no-deps .`.

## Recreate the data candidate

Use this PR's clean root and full Git history. Set RELEASE_PY to the absolute interpreter path in an isolated Python 3.13.5 installation of bin/posix-requirements.txt with hashes and the original release URL. Both v4 preparation and signing verification use the installed release, which includes the scoped v3 contract. For the admission commands set CACHE_PY to the Python 3.12.16 interpreter with ci/typed-cache-requirements.txt and CACHE_READER to the separate checkout of [the pinned CI consumer](https://github.com/levencode-labs/deploom-mcp/tree/2306152056667c4a60f2b66aa8d1dfda1ff7b365). Use Linux x64 and Node 24.24.0. The last verification step needs registry metadata access. Its output uses a fresh disposable key, so compare source digests across runs. The original [test receipt](proposal/preview.json) includes all three edition hashes, 720 verified shards, negative signature checks, the installed release readback and the explicit rejection of the test signature by the production key.

```sh
R=knowledge/review/receiving-20261213
S=10fd81e808095be3f24029022143d8637c744b08
T=$(mktemp -d)
node --test test/receiver-20261213.test.cjs
(cd "$R" && sha256sum -c acceptance.sha256 && python check_receipts.py before treatment-r111 trained-r111 trained-candidate final-r111 final-candidate --training training.jsonl)
env -u PYTHONPATH "$RELEASE_PY" "$R/prepare_candidate.py" --source "$S" --output "$T/inputs"
python "$R/rollup.py" "$T/inputs" > "$T/report.json"
cmp "$T/report.json" "$R/proposal/manifest.json"
git apply --check "$R/proposal/promotion.patch"
env -u PYTHONPATH "$RELEASE_PY" "$R/verify_preview.py" --input "$T/inputs" --site "$T/site"
```

[The promotion patch](proposal/promotion.patch) stages the four native inputs and the matching coverage assertions. It leaves the active publisher unchanged. A release requires the exact evidence commit to be on main. If the history is squashed or the corpus changes, regenerate the inputs and requalify. On a clean admission branch after that gate, apply the patch, regenerate both maps, verify the complete suite and require normal publisher and installed client readback. Never install the test key in a production trust store.

```sh
export PYTHONPATH="$CACHE_READER/src:$PWD/cache"
git merge-base --is-ancestor "$S" origin/main &&
git apply "$R/proposal/promotion.patch" &&
"$CACHE_PY" cache/coverage_map.py &&
"$CACHE_PY" cache/major_priorities.py &&
"$CACHE_PY" cache/coverage_map.py --check &&
"$CACHE_PY" cache/major_priorities.py --check &&
"$CACHE_PY" -m unittest discover -s cache -v
```

## Offline mirror checks

[local_mirror.py](local_mirror.py) accepts local repositories in a stable order and a complete signed v4 mirror. Keep all inputs, outputs, caches and logs in the source environment. Use fresh private output paths. The freeze step rejects fewer than 50 independent commits. A replay verifies the expected index and original bytes. It preserves the host scope policy, leaves private queries unscored and splits large batches without inferring a joint result. Only the signed public-mirror edition is checked. Registry parity, Git references, renderer and compiler identity and resolutions remain UNKNOWN pending local checks. These controls do not certify any real private installation.

```sh
unset PYTHONPATH
"$RELEASE_PY" "$R/test_local_mirror.py"
"$RELEASE_PY" "$R/local_mirror.py" freeze --repos "$@" --output "$PRIVATE/cohort.json"
"$RELEASE_PY" "$R/local_mirror.py" replay --repos "$@" --input "$PRIVATE/cohort.json" \
  --sha256 "$FROZEN_SHA256" --site "$MIRROR" --index-sha256 "$EXPECTED_INDEX" \
  --output "$PRIVATE/review.json"
```
