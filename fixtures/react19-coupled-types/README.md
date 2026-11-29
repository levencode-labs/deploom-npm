# Coupled React, React DOM and TypeScript types

The baseline installs React/React DOM 18.3.1, `@types/react` 18.3.12 and `@types/react-dom` 18.3.1. The target installs all four at 19.0.0. Both use TypeScript 5.9.3, Node 24.18.0 and npm 11.16.0. The target uses the same modern JSX transform and SSR check as the baseline.

An unchanged `JSX.Element` annotation builds on the baseline. The target emits TS2503. The minimal `React.JSX.Element` repair passes the same compiler flags and renders the exact same HTML. A separate held React 18 with React DOM 19 control must fail npm resolution with ERESOLVE. The type archives are bound to the installed versions and the raw-byte SHA-256 and lock SRI from the native receipt.

The locks reuse exact checked-in registry archive identities from the TanStack, React Markdown, peer migration, typed API, Vite and npm migration fixtures. This fresh fixture supplies coupled installation and acceptance receipts. Its scoped checks apply to this recipient.

Run from this fixture with Node 24.18.0 and npm 11.16.0:

```sh
npm ci --prefix before --ignore-scripts --strict-peer-deps --engine-strict --no-fund --no-audit
npm ci --prefix after --ignore-scripts --strict-peer-deps --engine-strict --no-fund --no-audit
node check.cjs --archives
```

[React 19 upgrade guide](https://react.dev/blog/2024/04/25/react-19-upgrade-guide#the-jsx-namespace-in-typescript)
