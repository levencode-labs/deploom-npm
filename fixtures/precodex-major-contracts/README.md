# Pre-Codex major migration contracts

Nine deterministic consumer fixtures prepare engineering evidence before paid
Codex trials. No model, Codex client, API key, or paid API request is involved.
`cases.json` freezes the exact transitions and **Node 24.18.0 / npm 11.16.0**.
Every dependency arm has its own exact manifest and npm integrity lock.

## Scope and source selection

The six missing major boundaries were selected from the existing 163-manifest
frontend index. `consumer-pins.json` retains immutable upstream lock URLs,
whole-lock byte counts and hashes, and the selected lock entries. These are
authored minimal consumers using selected real project versions. They do not
claim that the complete upstream project was migrated or accepted.

| Case | Exact transition | Baseline / held target / repair / independent control |
| --- | --- | --- |
| `testing-library` | React Testing Library 15.0.7 → 16.3.3 | A React counter renders, is queried, clicked and unmounted. An npm install omitting peer packages cannot load the target without the new explicit DOM dependency. Declaring DOM 10.4.1 restores the same behavior; absent and obsolete button queries remain negative. |
| `vite-react` | React plug-in 5.1.2 → 6.0.1; Vite 7.3.1 → 8.3.4 | A consumer Babel transform changes a visible React label in both dev server and production build. The removed inline Babel option loses the transformation on the target. An explicit pinned Rolldown Babel plug-in restores it; excluding the consumer from that transform loses it again. Click behavior runs in every arm. |
| `vue` | 2.7.16 → 3.5.45 | The old constructor mounts a working counter; the target rejects it. `createApp`, Vue 3 event props and `unmount` restore browser behavior. A missing state mutation remains observable, and disposal removes the button. |
| `angular` | Core 21.2.17 → 22.2.3 | Actual Angular CLI/AOT builds and Chromium check an NgModule provider and component click. The removed `createNgModuleRef` export fails the target build; `createNgModule` restores it. A wrong provider still builds but changes visible output. CLI/build 21.2.24 and TypeScript 5.9.3 belong to the baseline; CLI/build 22.2.4 and TypeScript 6.0.3 belong to the target. |
| `i18next` | react-i18next 16.5.8 → 17.0.13 | The same pinned i18next 26.7.2 instance and German resource produce a real `Trans` result. The changed generated key falls back to English; updating the resource key preserves interpolation and the strong element. Missing resources remain a failing translation control. |
| `webpack` | 4.38.0 → 5.106.2 | A real build emits a file-loader asset and executes browser path behavior. The target no longer provides the automatic Node path polyfill; an explicit path-browserify fallback restores both outputs. A false fallback builds but fails at runtime. |
| `babel` | Core 7.0.0 → 8.0.0 | The retained CommonJS loader boundary is combined with real pinned arrow/module transforms, a local consumer plug-in, and executed emitted JavaScript. An ESM import repairs the held loader failure. Missing arrow or consumer transformations are independently rejected. |
| `jest-dom` | 5.17.0 → 6.1.5 | Real Jest 29.7.0 and jsdom execute positive and negative matchers. The removed setup subpath fails; the root entry restores DOM content, accessibility and removal assertions. Poisoned visible text must fail the real runner. |
| `typescript` | 6.0.2 → 7.0.2 | The removed `baseUrl` fails compilation. Explicit paths restore clean emission, Node execution and a production browser bundle. Missing Node imports mapping and missing bundler alias mapping fail independently. A real type error cannot reuse seeded stale JavaScript. |

The Babel loader control uses `--no-require-module` in both arms: the claim is
about a consumer whose runtime does not support synchronous ESM loading, not
about every Node 24 configuration. The webpack 4.38.0 replay requires
`--openssl-legacy-provider`; that identical test-process flag is kept in both
arms to isolate the webpack 5 polyfill change. It is not the recommended
migration fix or a production runtime setting.

All three React Testing Library arms intentionally use `npm ci --omit=peer`.
Ordinary modern npm can automatically install that peer. The record's
applicability must say that the consuming workspace omits peers or otherwise
requires explicit peer declarations; it must not claim every npm 16.x install
fails. Framework companions are a fixed fixture cohort; the exact tuple and
the receiving application's policy must be checked before applying guidance.

## Reproduction

Use the frozen Node/npm versions, from the repository root:

```sh
python ci/install_precodex_fixtures.py angular
node fixtures/precodex-major-contracts/tools/node_modules/playwright/cli.js install chromium
node fixtures/precodex-major-contracts/check.cjs angular --report build/precodex-knowledge/angular/execution.json
```

Replace `angular` with a case in `cases.json`. Browser cases require the pinned
Chromium and its operating-system libraries. After installing all arms,
`node fixtures/precodex-major-contracts/check.cjs --all` executes every case.
The checker verifies installed direct versions against each lock, binds every
tracked fixture input, refuses tracked-input changes during execution, and
requires a clean source in CI. Browser reports identify the actual launched
Chromium executable by SHA-256 and version.

`Pre-Codex knowledge contracts` freezes nine mandatory Linux jobs with
`fail-fast: false`, strict peers and engines, disabled lifecycle scripts,
and the exact Node/npm versions. Original failure reports are retained as
artifacts when available. A report's hash proves byte identity, not execution;
qualification also requires the successful jobs on the reviewed exact source.

## Admission boundary

Fixtures must be reviewed, qualified and merged to trusted main before a
separate knowledge change cites their immutable source. The existing v2/v3
signers, source-ancestry checks and explicit evidence ledger remain required.
New fixtures do not automatically increase the generated 30-package milestone.
Candidate source is not published or installed evidence. Recipient project
acceptance and complete dependency archive evidence remain `UNKNOWN`.

Relevant primary references:

- [Testing Library peer dependency documentation](https://testing-library.com/docs/react-testing-library/intro/).
- [Vite React plug-in changelog](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react/CHANGELOG.md).
- [Vue 3 global application API migration](https://v3-migration.vuejs.org/breaking-changes/global-api.html).
- [Angular version compatibility](https://angular.dev/reference/versions) and [Angular 22 changelog](https://github.com/angular/angular/blob/22.0.0/CHANGELOG.md).
- [react-i18next changelog](https://github.com/i18next/react-i18next/blob/master/CHANGELOG.md).
- [Webpack 5 migration guide](https://webpack.js.org/migrate/5/).

References describe upstream changes. The executable, source-pinned fixtures
and their inspected qualification results establish only the scoped claims above.
