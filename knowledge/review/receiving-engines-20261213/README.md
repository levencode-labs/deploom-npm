# Node engine cutoffs observed in public upgrades

Four first-parent changes from the frozen working cohort supply exact direct lock transitions. The before and after receiver locks agree with `engines.node` from the exact published source tags. Replayed locks preserve the expected SHA-256 from the working cohort. All four sampled old runtime versions satisfy the old engine declaration and fail the new one. The proposed replacement runtime satisfies the new declaration. No receiver scripts or installer ran.

| Working project | Exact transition | Node version rejected by target | Node version covered by target |
| --- | --- | --- | --- |
| webpack-contrib/postcss-loader | ESLint 8.57.0 → 9.32.0 | 18.12.0 | 18.18.0 |
| webpack-contrib/sass-loader | ESLint 8.57.1 → 9.32.0 | 20.8.1 | 20.9.0 |
| antfu-collective/vitesse-lite | ESLint 9.28.0 → 10.0.2 | 22.12.0 | 22.13.0 |
| webpack/webpack-dev-server | Babel Core 7.29.6 → 8.0.6 | 22.15.0 | 22.18.0 |

In the Babel case, holding `@babel/preset-env@7.29.2` conflicts with the target Core version. The receiver selected `@babel/preset-env@8.0.6`, whose peer admits the target. Other plugins and the project build need recipient checks.

## Replay

Run `node --test test/receiver-engines-20261213.test.cjs` to check the retained claims and reject substitution of an old release or lock entry. For a source replay use Python with PyYAML 6.0.3 and semantic-version 2.10.0. Populate three bare repositories under a local source cache. `engine-study.git` contains both exact commit objects from each receipt row, fetched from the named receiver repository with their first-parent relationship intact. `eslint.git` and `babel.git` contain the release commits in [the retained observations](../../../fixtures/receiving-engines-20261213/observations.json). Fetch only read-only upstream Git objects. Run `python fixtures/receiving-engines-20261213/replay.py /path/to/source-cache` from this repository.

The warning applies to observed Node versions allowed by the source release and excluded by the target. An absent Node version yields `UNKNOWN`. Run `python knowledge/review/receiving-engines-20261213/test_prepare.py` with the published MCP reader and `semantic-version` available to check the engine boundaries.

`prepare.py` adds the four records to a new offline preview directory. Use the existing 63-record candidate as `--base`, the exact evidence commit as `--source`, and an unused directory as `--output`. The publisher still requires that source on trusted `main`, public registry checks, coverage map regeneration and its normal signing and installed readback gates. Do the independent holdout replay after source and candidate are fixed.
