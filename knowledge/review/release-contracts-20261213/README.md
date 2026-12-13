# Public release declaration audit

This review evaluates published MCP 0.2.38 on three isolated data sets. Read the [primary comparison](../receiving-20261213/DELIVERY.md) first. All numbers below concern static evidence. None certify a successful installation, build, runtime or API migration. A test index number does not identify a deployed edition. Compare signed source digests because the live sequence can reach the same numbers.

## Admission evidence

* The [baseline](../receiving-20261213/r111-map.json) was the production-signed r111 with 1,551 records, 1,535 distinct exact triples and 44 same-major triples. It covered 1,542 npm, 9 pnpm and 6 Yarn records. Overlap across manager labels is allowed.
* The [first preview](preview114.json) included 63 reviewed records from #212 and four engine declarations from #215. It added no applicable exact cards to the 75-case study.
* The [second preview](preview115.json) adds 158 public release constraints from #217 to those 1,618 rows. The resulting 1,776 records cover 700 packages, 1,730 distinct triples, 210 same-major triples and 1,714 npm, 186 pnpm and 198 Yarn records. Manager labels indicate applicability of a declaration. They cannot prove an installation profile. The preview rechecked 262 public version endpoints for all 225 added records, signed and read 240 shards for each of v2/v3/v4 with a disposable key and rejected signature tampering.
* Zero of the original 285 component classifications changed. The final arm delivered nine applicable signed constraints. [Independent lock audit](../receiving-20261213/confirmed-r115.json) confirmed eight additional details on four projects, including one required alignment. The ninth needs a Node observation. No additional points were added to the original 69/75 useful or 58/75 complete totals.
* [Released reader controls](../receiving-20261213/controls/published-038-log.json) replay the existing synthetic matrix with zero false positives in 110 contradictions, 22 unknowns from 22 incomplete observations, and five expected positives. [Training examples](working-examples.jsonl) and the synthetic matrix do not enter either evaluation.

## Recurring transitions on other projects

The [protocol and cohort](PROTOCOL.md) were committed in 8d9b20131577750c6209355ab3a2b0e12c737d7c before the release evidence in 3e5a7f8be80900bd918699d4e3770d0b2501485a. The authors used only the existing 288 training cases. The 75 primary cases and this 572-edge check have no projects in common with the training inputs or each other. Of the 92 listed projects four were inaccessible and 32 had no supported root lock. We identified 4,166 direct upgrades in 937 changes across 54 projects. Exactly 572 repeated training triples occurred in 300 upstream changes on 45 projects. All 572 remain in the denominator. This estimates the utility of release declarations on **repeated transitions**. Extrapolation to all changes or to PnP would be misleading.

| Installed reader on 572 requests | Exact retrieval | Any applicable exact card |
| --- | ---: | ---: |
| Production r111 | 3 | 0 |
| Preview with 1,618 records | 44 | 9 |
| Preview with 1,776 records | 158 | 45 |

[The paired report](findings.json) credits 35 additional, nonduplicate named constraints in 32 commits on 12 repositories, covering 12 distinct triples. On 26 edges the target range excludes the previous provider and the new provider satisfies it. Three admit the retained version. Six more are confirmed as declarations only. The two organizations represented in these positive observations are webpack-contrib and unjs. This concentration matters. We found 29 such decisions in 259 npm queries and six in 308 pnpm queries. The single Classic and four explicit Berry node_modules queries contributed zero. No extra PnP observations were available. The primary evaluation still covers all five profiles.

Of 572 queries, 436 had no new release contract, nine had no matching new card in the reply, 91 returned UNKNOWN for the new contract and one already mentioned the constraint. No applicable record disappeared. Fourteen replies lost a separate fallback diagnostic compared to r111. In these cases the baseline had neither a locked source nor a confirmed declaration and earned no decision. The installed reader requires a visible project root, matching manager and owning lock entry to resolve uncertainty. An UNKNOWN with just a generic next step receives no credit. This is a remaining reader limitation.

## Replay from the repository root

Follow [the generation procedure](RELEASES.md) in a checkout with the evidence and the release reader pins, for example 4aad0673e62bf2c1029117a2bf7a316b151831e2. Use the review scripts from the admission PR (including compare.py) by copying this review directory into that worktree. The earlier evidence commit contains only the generation and collection scripts. Use a clean Python 3.13.5 environment with the installed MCP 0.2.38 wheel and exact dependencies, including PyYAML, and the JS parser package-lock below. Use a fresh directory for each candidate, receiver restoration and observation. Set PY to the installed interpreter, and BASE to a valid production r111 mirror. No public signing secret is used. The baseline cannot be treated as current once expired. Historical receipts then remain the evidence of the original run.

The following shell commands fetch only Git objects from the exact project heads. They run no recipient code. The first selection step needs all 88 accessible histories. For a direct replay of frozen cases one can instead use only the 45 histories named in cohort.jsonl and skip selection. If an object becomes unavailable, report it and retain its case.

```sh
set -eu
R=knowledge/review/release-contracts-20261213
D=knowledge/review/receiving-20261213
F=fixtures/receiving-contracts-20261213/contracts.json
unset PYTHONPATH
mkdir -p ../repos
while read -r repo head; do
  [ "$head" != unavailable ] || continue
  dir="../repos/$(printf '%s' "$repo" | sed 's|/|--|g')"
  git init --bare --quiet "$dir"
  git -C "$dir" fetch --no-tags --depth=150 "https://github.com/$repo.git" "$head"
done < "$R/heads.txt"
"$PY" "$R/select_wave.py" --review "$D" --repos ../repos --heads "$R/heads.txt" --out ../selected
cmp "$R/cohort.jsonl" ../selected/cohort.jsonl
"$PY" "$R/observe.py" restore --npm . --repos ../repos --inputs ../inputs
cmp "$R/additional.json" ../inputs/additional.json
npm ci --prefix "$D/independent" --ignore-scripts --no-audit --no-fund
node "$R/lock_oracle.cjs" ../inputs "$D/independent" "$F" > ../oracle.jsonl
cmp "$R/oracle.jsonl" ../oracle.jsonl
"$PY" "$R/verify_wave.py" --revision 114 --input ../second --site ../s114 \
  --source 132cd135872ccaac7d3232bb1dfb6dfa79fa6166 \
  --v2-sha256 3d5e6326bfbf33c878d892f248e9031301027c0a61d68e015878879610f83304
"$PY" "$R/verify_wave.py" --revision 115 --input ../preview --site ../s115 \
  --source 3e5a7f8be80900bd918699d4e3770d0b2501485a \
  --v2-sha256 5af22e17bd7b78f2c498c9332e5a5e18b8925a6987e17931f73d7294d96e1c4e
observe() {
  "$PY" "$R/observe.py" query --npm . --inputs ../inputs "$@"
}
observe --site "$BASE" --out ../seen111 --sha256 1bffb260f2bef552eb52125601005b244d1a64d26320f0bc13eda5ed1e037b31
observe --site ../s114 --out ../seen114 --test-key ../s114/test-public.hex \
  --sha256 9323fd77a18e204cfdc2bf752c5319f9348c77a0433084270eb488ff134329db
observe --site ../s115 --out ../seen115 --test-key ../s115/test-public.hex \
  --sha256 d27f3ad49de1b1542510b82234117fda4cbbaa6fb5e60abfb5b48c69afeab0f4
"$PY" "$R/compare.py" ../seen111 ../seen114 ../seen115 --out ../findings.json
```

Test keys, index hashes and response digests vary after re-signing. Compare the source digests, counts, profiles and per-edge findings. For live readback of the expanded edition replace the final preview site with the deployed mirror, keep its source digest and omit the test key. The publisher reader must accept the live signature without a trust override.
