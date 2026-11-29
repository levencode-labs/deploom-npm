# npm peer migration receipts

`cases.json` fixes the twenty existing knowledge cards and preserves each
original record's canonical SHA-256. Positive arms share eighteen npm profiles.
Each profile installs from its exact lockfile and runs the same application
check for its package family. For the held arm, the only manifest change from
the baseline is the package's target version. The attempted strict resolution
must report `ERESOLVE` against the exact held peer and leave the lock intact.

| Package | Behavior checked in baseline and repair |
| --- | --- |
| `react-dom` | Static markup renders the expected HTML and escapes text. |
| `react-dropzone` | The rendered input is a file input and its multiple-selection flag follows the setting. React and React DOM are aligned in the repair. |
| `stylelint-config-recommended` | Valid CSS passes. The same invalid color is rejected with the rule enabled by that configuration version. |
| `@vitest/coverage-v8` | The tests run and report 100% line coverage for the application module. |

Vitest 4.0.0 uses Vite 6.4.6 in the repaired profile. The separate
`controls/vitest4-vite7` profile first installs matching Vitest and coverage
4.0.0 with Vite 7.3.8, then reproduces the coverage-runner error with the same
app check. Vite 7.3.8 calls `getBuiltins`; Vitest 4.0.0 handles every invoke as a
module fetch. The held negative still isolates the peer error by preserving
the baseline Vite resolution. Vite versions for Vitest 1, 2, and 3 are frozen in
their baseline lockfiles.

Run on Ubuntu 24.04 with Node 24.18.0 and npm 11.16.0.

```sh
node --test fixtures/peer-migration-receipts/check.test.cjs
python -B fixtures/peer-migration-receipts/replay.py --result peer-receipts.json
```

The [retained report](execution.json) binds the checkout, runner inputs,
manifests, lockfiles and command output digests. The [qualification receipt](qualification.json)
identifies the [frozen GitHub Actions run](https://github.com/levencode-labs/deploom-npm/actions/runs/46288483870). Its conclusions apply to the tested fixture conditions.
Dependency archive attestation and recipient project applicability remain
unknown.
