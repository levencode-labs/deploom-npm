# Released reader comparison on frozen recipients

The same released MCP 0.2.38 wheel reads each edition from an empty temporary cache. The baseline uses its bundled production key. A candidate uses the isolated verification key only in its own verifier and child process. A test sequence number does not designate a release. Treat these as static declaration and lock decisions. None of these runs installs a receiver or executes its tests.

## Replay

Use the original [frozen rubric](RUBRIC.md) and [reconstruction procedure](REPLAY.md) from this directory. First verify the 75 first-parent transitions and compare the JS oracle against `independent/checked.jsonl`. Use Python 3.13.5 with pip and the hashed `bin/posix-requirements.txt` for CLI 0.2.35. Set PY to the absolute path of the installed interpreter, CI to that checkout's ci directory and BASE to the complete r111 mirror root containing v4. Unset PYTHONPATH. The installed guard verifies the direct wheel URL and SHA-256, installed RECORD bytes and bundled Core inventory. Missing direct installation hashes are an error. Use the original release URL with pip to retain them.

```sh
unset PYTHONPATH
"$PY" evaluate_receivers.py --site "$BASE" --out new-base
"$PY" record_delivery.py --ci "$CI" --site "$BASE" --arm new-base --output new-base.json
"$PY" evaluate_receivers.py --site "$SITE" --test-key "$PIN" --out new-candidate
"$PY" record_delivery.py --ci "$CI" --site "$SITE" --test-key "$PIN" --arm new-candidate --output new-candidate.json
python check_receipts.py new-base new-candidate --training training.jsonl
python check_delivery.py new-base.json new-candidate.json
```

For each isolated candidate use its own SITE and matching public test PIN. Use new output paths for each run. Keep the raw arm directories locally for response inspection. The compact receipts retain response hashes instead of local paths and full payloads. If the live signature window has expired, validate historical receipts offline or re-sign fresh isolated inputs through the normal preview process. A new signature can change response hashes. No clock or expiry override is used.

## Interpretation

Each row holds one hash of the canonical structured response, a decision mask in the package order of the frozen case, and a single round trip over stdio. A one in the mask means the original rubric gave that component credit. Both gain and loss counts compare the same indices. Distinct payloads or extra retrieved cards alone do not earn credit. The coverage axes refer to all 285 components. The missed-case breakdown only counts components in unsuccessful cases.

The timer surrounds the installed client's `call_tool`. It excludes server startup, initial import, initialization and tool discovery, and includes the first query. Byte size counts the first response text in UTF-8 once, excluding protocol framing and the duplicate structured field. P95 uses nearest rank. These timings describe one ordered pass on a shared host. Performance conclusions need repeated controlled measurements. The offline checker validates historical summary consistency and pairing. It does not repeat source or signature verification.

## Retained runs and supplementary audit

From the frozen study directory, run the historical comparison with `python check_delivery.py r111.json r114.json r115.json`. The 1,551-record publisher baseline and the two previews of 1,618 and 1,776 records scored identically, with 69 useful cases, 58 complete cases and 253 confirmed component decisions. No gained or lost positions were observed under the original rubric.

Separately, the last preview surfaced 18 exact same-manager matches across 13 cases. Nine were UNKNOWN. All nine APPLICABLE results went into a post-score check of extra constraints. The table does not add any points to the frozen test. Three cards needed an extra snapshot-pinned evidence lookup to recover the full action. That lookup is excluded from the recorded batch latency.

| Observation | Count | What the recipient locks establish |
| --- | ---: | --- |
| Held provider fits | 4 | The selected undici-types or espree version remained in its owning package's range. |
| Old provider excluded | 1 | ESLint 8.57.0 selected @eslint/js 8.57.0 in a Classic lock. The prior 8.56.0 failed the exact target requirement. |
| Optional peer absent | 3 | The Vitest coverage provider was optional and absent on both sides. Enabling it would require the matching provider version. |
| Host unverified | 1 | A TypeScript engine declaration cannot establish the actual Node version from a Berry lock. |

[The observations](confirmed-r115.json) bind each check to the upstream revision and retain the action and target-specific verification. These are individual constraints. The audit does not certify installation, activation of optional features, or success of an upstream test suite.

For a new comparison, first follow the replay procedure above with the final test edition and the same installed reader. The supplementary auditor requires the original review directory, restored receiver files, pinned independent parser packages and the frozen release contract fixture. Run from this directory and select fresh output paths.

```sh
"$PY" expand_delivery.py --ci "$CI" --site "$SITE" --test-key "$PIN" --arm new-candidate --receipt new-candidate.json --out details.json
node confirm_delivery.cjs new-candidate.json details.json ../../../fixtures/receiving-contracts-20261213/contracts.json > rechecked.json
cmp confirmed-r115.json rechecked.json
```

A newly signed copy changes the snapshot hash. For such a copy verify equal source digests first, then compare the counts and observations separately. The check is specific to the recorded set of applicable cards. It fails on unsupported evidence shapes so a new reader or data wave requires its own audit.

## Published edition r116

[Deployment and installed readback](https://github.com/levencode-labs/deploom-npm/actions/runs/49152871232) used the admitted [source commit](https://github.com/levencode-labs/deploom-npm/commit/75b0800b7b96063cf95e1fd157eff836e8d90f56). The first remote v4 refresh failed. Retrying the installed verification step passed. The independent [readback](../release-contracts-20261213/published116.json) also used the unmodified published MCP 0.2.38 wheel and its production key, with a fresh mirror of the deployed bytes. All 720 shard digests, production signatures, complete record sets and reviewed source hashes matched. Altering the index signature caused refusal for each schema. The typed binding check returned 570 exact results and excluded 186 unsupported manager queries. These lookups measure contract delivery only.

[The production receipt](r116.json) reproduces all 75 cases, 285 component decisions and 75 stdio round trips. Its [supplementary audit](confirmed-r116.json) verifies the same eight constraints and leaves the same Node host unresolved. For the [other 572 requests](../release-contracts-20261213/published-recurrence.json), the reader verified the publisher signature and reproduced all the original observations and counts, including the 35 additional decisions. The two samples remain separate. Neither a matching card nor a hash alone earns a decision.

| Profile or slice | Useful on r111 | Useful on r116 | Complete on r116 | Exact applicable cards on r116 |
| --- | ---: | ---: | ---: | ---: |
| npm | 13/15 | 13/15 | 13/15 | 7 |
| pnpm | 15/15 | 15/15 | 10/15 | 0 |
| Yarn Classic | 13/15 | 13/15 | 11/15 | 1 |
| Berry node_modules | 15/15 | 15/15 | 14/15 | 1 |
| Berry PnP | 13/15 | 13/15 | 10/15 | 0 |
| Patch | 12/15 | 12/15 | 12/15 | 1 |
| Minor | 39/40 | 39/40 | 31/40 | 5 |
| Major | 18/20 | 18/20 | 15/20 | 3 |
| Joint | 38/40 | 38/40 | 27/40 | 8 |
| Single | 31/35 | 31/35 | 31/35 | 1 |
| All cases | 69/75 | 69/75 | 58/75 | 9 |

Six cases remained unscored. The nine components in these cases lacked a package (3), an exact transition (5) or sufficient applicability evidence (1). The local lock owner was ambiguous in two npm cases, the source lock version was unavailable in two Classic cases, and two PnP cases had package or transition gaps. The net change in the primary useful, complete and component scores is zero. The gain in verified constraints is reported separately above.

The observed median and p95 were 355 ms and 1,786 ms for the r116 stdio batch, with median 4,938 UTF-8 text bytes. The r111 run measured 527 ms, 4,321 ms and 4,167 bytes. These are single runs under different background loads, unsuitable for a speedup claim.

The offline check from this directory verifies recorded identities and decisions, including negative mutations of the compact receipt. It does not establish present freshness. Live verification requires the actual published index, signatures, freshness and shards. Use a clean checkout of the publication commit for native verification. Use the scripts here for the receiver rerun.

```sh
python check_delivery.py r111.json r114.json r115.json r116.json
python check_published.py
"$PY" evaluate_receivers.py --site "$LIVE" --out live-arm
"$PY" record_delivery.py --ci "$CI" --site "$LIVE" --arm live-arm --output live.json
"$PY" expand_delivery.py --ci "$CI" --site "$LIVE" --arm live-arm --receipt live.json --out live-details.json
node confirm_delivery.cjs live.json live-details.json ../../../fixtures/receiving-contracts-20261213/contracts.json > live-confirmed.json
cmp confirmed-r116.json live-confirmed.json
```

Here LIVE is a complete valid publisher mirror with the pinned r116 index. The historical comparison still requires r111 first. The production r116 receipt has its own exact digest pin and is distinct from both test editions. See the [additional replay procedure](../release-contracts-20261213/README.md) to rerun the recurrence cohort with a publisher root. The public website will advance to newer editions. No expiry override or replacement key is used.
