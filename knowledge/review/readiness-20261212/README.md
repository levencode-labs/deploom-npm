# Applicability cohort, 12 December 2026

The cohort contains 20 distinct `(package, from, to)` tuples. Demand by exact
transition is unobserved. Selection first retains the ten transitions with
independent receiving-project receipts. The other ten use the number of repositories
declaring each package in the pinned 155-repository sample as an adoption proxy, then
favor an exact transition with existing behavior or typecheck evidence and
a condition the v4 reader can observe. Those counts describe packages in the
sample. Exact transition frequency, relevance in a particular codebase and
success rates remain unknown. [Package declarations and priorities](../major-priorities.json)

## Receiving projects

The retained receipts tie each exact transition to an upstream source revision,
manager, lock and test command. The new context checks vary the declared
manager version on local fixtures while keeping the lockfile manager fixed.
Each varies the exact tested version, a contrary version and a missing
declaration. Five pnpm transitions return `UNKNOWN` through the public
reader because its project capability route reports `unsupported-manager`.
The corresponding predicate checks use a supplied pnpm observation and read
the fixture's version declaration. [Original cases and verification](../receiving-20261210/README.md)

| Case | Exact transition | Receiving project | Existing proof |
| --- | --- | --- | --- |
| T01 | TypeScript 4.9.5 → 5.9.2 | ts-essentials | Types |
| T02 | TypeScript 5.9.2 → 6.0.3 | Vite React plugin | Types |
| R01 | React 19.1.1 → 19.3.1 | Zustand | Behavior |
| R02 | React DOM 19.0.0 → 19.3.1 | React Testing Library | Behavior |
| V01 | Vite 6.3.5 → 7.1.3 | Vitesse Lite | Behavior |
| V02 | Vite 7.0.6 → 7.1.3 | Vite React plugin | Behavior |
| E01 | ESLint 9.15.0 → 9.33.0 | ts-essentials | Behavior |
| E02 | @eslint/js 9.28.0 → 9.33.0 | ESLint Markdown | Behavior |
| D01 | jsdom 26.1.0 → 27.0.0 | Zustand | Behavior |
| D02 | @testing-library/jest-dom 5.11.6 → 6.9.1 | React Testing Library | Behavior |

The retained evidence includes coupled changes, baseline prerequisites and
native runner limits described in the original receipts. A matching manager
version confirms the declaration only.

## Transitions with retained fixture checks

Each new predicate binds a reviewed record digest and a specific narrative
condition. All ten predicates are partial. A positive observation confirms a
bounded fact while the unobserved parts of the condition remain `UNKNOWN`.
For these transitions the follow-up check still needs a complete, independent
receiving project with the exact dependency tuple. Five tuples also have
archived fixture runs in Stage B or Pre-Codex: TypeScript 6.0.2 to 7.0.2,
Prettier, Zod, Angular and Babel. Some replay a different condition for the
same tuple. All ten remain open for independent receiving-project replay.

| Package (sample repositories) | Exact transition | Observed condition | Contrary input / unknown input | Existing proof |
| --- | --- | --- | --- | --- |
| TypeScript (115) | 6.0.2 → 7.0.2 | Direct `compilerOptions.baseUrl` | Direct config without the key / inherited config | [Types](../../../fixtures/typescript-csv-transitions/check.cjs) |
| TypeScript (115) | 5.1.6 → 5.2.2 | Direct `compilerOptions.moduleResolution` | Direct config without the key / inherited config | [Types](../../../fixtures/npm-migrations-batch-004/check.cjs) |
| Vite (73) | 5.0.0 → 6.0.0 | Direct `resolve.conditions` | Direct config without the key / composed config | [Behavior](../../../fixtures/npm-github-api-contracts/check.cjs) |
| Prettier (73) | 2.8.8 → 3.0.0 | Call lexically bound to `prettier.format` | Shadowed function / dynamic module | [Behavior](../../../fixtures/npm-migrations-batch-004/check.cjs) |
| Vite (73) | 7.3.6 → 8.3.8 | Direct `build.rollupOptions.output.manualChunks` | Direct config without the key / composed config | [Behavior](../../../fixtures/vite8-vue-runtime-chunks/check.cjs) |
| Vitest (72) | 4.1.10 → 5.0.0 | `vi` imported from Vitest | Only `it` is imported / dynamic module | [Behavior](../../../fixtures/vitest5-hoisted-mocks/check.cjs) |
| Zod (48) | 3.25.76 → 4.6.7 | Call lexically bound to `zod.record` | Shadowed function / dynamic module | [Types](../../../fixtures/zod4-record-key-schema/check.cjs) |
| @testing-library/user-event (35) | 13.5.0 → 14.6.7 | Call lexically bound to user-event `type` or `tab` | Shadowed variable / dynamic module | [Behavior](../../../fixtures/user-event14-await-interactions/check.cjs) |
| @babel/core (29) | 7.0.0 → 8.0.0 | Direct CommonJS load of Babel | ESM import / dynamic module | [Behavior](../../../fixtures/precodex-major-contracts/babel.cjs) |
| @angular/core (7) | 21.2.17 → 22.2.3 | Call lexically bound to `createNgModuleRef` | Calling `createNgModule` / dynamic module | [Behavior](../../../fixtures/precodex-major-contracts/angular.cjs) |

## Mixed-lock controls

React 18.3.1 to 19.3.0, React DOM 18.3.1 to 19.3.0 and React Testing Library
15.0.7 to 16.3.3 remain exact advisory cards. Their applicability remains
`UNKNOWN` when the resolved dependency for the consumer has not been
established. Each control places a different version at the root and the
version cited by the card under the nested owner. The three replacement
transitions above are TypeScript 5.1.6 to 5.2.2, Vite 5.0.0 to 6.0.0 and
Babel 7.0.0 to 8.0.0.

A separate historical Stage B React DOM card still has a held-version rule.
On the mixed React Transition Group lock it returned `UNKNOWN` without a
bound selection. With React DOM selected, its version predicate returned
`NOT_APPLICABLE` based on the root 2.9.0 entry while a nested owner held
4.4.5. Resolving that owner requires a reader change for the historical rule.

The v4 source parity check verifies all 20 exact transitions and their
existing evidence levels. Its installed-reader phase queries the locally
verified v4 fixture data for all 60 contexts and three separate mixed-lock controls. It checks that inspection
preserves the input files. Test signing uses an ephemeral key. The v2/v3
corpus and prior receiving-project evidence are unchanged.
