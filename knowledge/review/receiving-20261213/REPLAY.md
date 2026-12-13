# Public first-parent receiver replay

The frozen cohort in `holdout.jsonl` contains 75 unique public upgrade commits across 40 repositories and 285 comparable, stable direct upgrades (281 different package/version triples). The 75 source and target pairs are represented by 150 upstream roots, not by synthetic fixtures. Ten cases change only the lock among the manifest and lock pair. Both Yarn Berry profiles have an explicit `nodeLinker` and an exact manager declaration. The manager version is absent for 13 npm cases and 14 Classic cases. No version is imputed there.

No project or commit intersects the separately frozen 288-case training file (SHA-256 `037131002e3dc6b6bf1ac1d308257675c7922a386b2b905dc2826cffe8dc15bb`). The selection targets in RUBRIC.md were balanced per manager, preferring less represented projects and recent qualifying commits. The input file freezes each selected SHA, its first parent, lock and manifest hashes, additional configuration hashes, and expected exact root changes before any scoring. Changes omitted from this unit include transitive-only versions, prereleases, additions and removals, and unsupported or ambiguous nonregistry selectors. This is a stratified diagnostic challenge, not a random estimate of all ecosystem migrations.

## Reconstruct and verify the expected results

From this directory, use Git 2.56.1, Python 3.12.16 with PyYAML 6.0.3, Node 24.24.0 and npm 11.21.3. The Python verifier fetches pinned public commits over Git HTTPS into `repos/` and materializes just the selected root files into `receivers/`. Git reads objects directly without checkout. The JS oracle installs its own pinned parser dependencies with lifecycle scripts disabled. Neither verifier runs commands from the recipient projects.

```sh
sha256sum -c acceptance.sha256
python3 extract_holdout.py --verify holdout.jsonl
npm ci --prefix independent --ignore-scripts --no-audit --no-fund
node independent/check-locks.cjs > checked-replayed.jsonl
cmp independent/checked.jsonl checked-replayed.jsonl
```

The JS oracle uses the Yarn v1 and Berry parsers, full pnpm YAML documents, native JSON and npm semver. It independently verifies 285 before/after direct pairs and 2,020 unchanged-version observations. It checks the compatibility of the recipient's old declaration against the proposed target, and the old and new lock against their respective declarations. Source and head versions are inside their own ranges for all changes. In 46 cases at least one requested target is outside the original range. A catalog reference is resolved through the root workspace file. This is a static check only.

## Installed public replay

Run each comparison with the matching installed wheel and dependencies. Point SITE to a directory containing the complete signed `v4/` tree. Make the output directory new for each run. The mirror importer verifies the signatures and freshness before loading the snapshot into a fresh temporary database. The runner enables cache-only mode before invoking the installed MCP server tool and compares its text and structured payloads. There is no HTTP request, installation or test run on a receiver during this stage. A stale snapshot is rejected. A later live edition cannot substitute for the recorded index digest.

```sh
"$INSTALLED_PYTHON" evaluate_receivers.py --site "$SITE" --out rechecked
```

A wheel installed in an isolated target directory may be selected with `PYTHONPATH` pointing at that installed directory. An experimental candidate signed by a separate test key may be replayed only as a test with `--test-key "$TEST_PUBLIC_HEX"`. The test process binds the verifier to that public key in memory and labels the receipt `isolated-test-key`. This does not establish publisher trust. No key file or installed package is rewritten.

The scoring rules are fixed in RUBRIC.md. For clarity, `missedCaseAxes` counts component queries among unsuccessful scenarios, so its sum can exceed the number of failed cases. `allComponents` is the stricter full-batch count. The initial transport-only attempt mistakenly used a camelCase property while the installed Python SDK exposes snake_case. The corrected runner checks both the SDK object and wire contents. All receivers were rerun with the same rubric and oracle. No transport failures are reported as valid negative answers.

## Audit stored evidence

```sh
python3 check_receipts.py before treatment-r111 --training training.jsonl
```

Supply the actual training file path if different, or omit the training option for a receipts-only check. Additional run directories are positional arguments. This checks the frozen input hashes, disjointness, complete order and exact request identity, stored wire hashes, profile evidence, independent declaration decisions and aggregate scores. It checks historical receipts, without substituting for a live installed signature and freshness check.

The baseline uses published MCP 0.2.37, wheel SHA-256 `139577318ac07050be3d9ce4b64caf222ba52bb966f3224f9aea373e092fc590`. The first reader-only comparison uses the separately built unpublished wheel SHA-256 `49cb08b1e3aebadd7f5c78ac097a5c82dc3d750e2021387117e131395a8cc0db`. Both use the exact same publisher-signed revision 111, v4 index SHA-256 `32b4e1001c7daff328aaa29ed8ed07c3344fdf2a93634188efe836fcb786c21b`. A reader-only improvement is distinct from a change to the signed cards.

For a second transport check with the matching publisher-signed edition and installed wheel, run the official Python MCP client over stdio. The command checks initialization, tool discovery, the exact 75 argument batches, wire/structured equality and full payload parity against the stored handler receipt. It writes an additional `stdio.json` into the selected run directory. The ordinary path uses only the installed publisher key. For isolated experimental receipts only, append the same explicit test key to the stdio invocation. The script verifies the distinct key against the marked experimental receipt and sets the alternative test pin in the verifier and the local child process only. The transport result remains test-only.

```sh
"$INSTALLED_PYTHON" verify_stdio.py --site "$SITE" --arm before
```

The later training-only reader, SHA-256 `e2532699bec1338b618d578f93a5fc1f1f5b21b72fc459f196963e67fae77adc`, is measured in `trained-r111`. The first reader missed the pnpm and total floors. The intervening build had a source-level regression where the selector fallback dropped the precise manifest section. It was corrected against training before being applied to this cohort. The holdout, oracle and scoring code stayed unchanged.

## Final paired measurement

Use `final-r111` and `final-candidate` for the isolated effect of the 63 added records. Both use the same installed experimental wheel with SHA-256 `98044aff8bbe251400631b7c88bb78460fd3255fcb60cad432756b769945c982`. The last edition is an isolated test candidate, v4 index SHA-256 `b5fc495d9bb004f052927994b273953b3b1be90e7c077fbaa647eeb2cdc076b8`. The prior experimental `trained-candidate` has a distinct test key and earlier pinned evidence. Do not mix those two receipts, or treat test-only verification as a publisher signature.

```sh
python3 check_receipts.py before treatment-r111 trained-r111 trained-candidate final-r111 final-candidate
python3 compare_arms.py before final-r111 final-candidate
```

The final reader resolved 69 of 75 cases with each of the two editions. All 69 were the same projects and commits. The newer data made four exact same-manager queries visible in three cases, and provided two exact pairs for investigation under a different manager. Two matching same-manager cards were contradicted by workspace requirements, and two lacked enough evidence. None was fully applicable. The conservative rule excluded two contradicted rows from individual diagnostic credit. Complete batch coverage fell from 58 to 56 cases and component coverage from 253 to 251 of 285. The measured case-level increase relative to the published baseline came from the reader's local diagnostics. No case-level gain can be attributed solely to the added records in this cohort.

The six unsuccessful scenarios included three queries for absent packages and six without the exact pair. Two cases were npm, two Classic and two PnP. All six had a verified response, but no qualifying recipient decision. The comparison measures the ability to diagnose a proposed change using root manifest and lock evidence. It does not establish that the project builds, that peer validation passes, or that all target pairs must be upgraded together.
