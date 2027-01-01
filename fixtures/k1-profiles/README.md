# Three conditional upgrade probes

The [replay instructions](../../research/k1/README.md) use the original
research entry points. They delegate to this directory. The 12 locks are
unchanged from c85f36a0bb068d876bc2b3cec9c353c9c8dfdb2a.
Run all four arms for each manager before evaluating any claim.
The evidence file identifies the three primary package pairs only.
The held configuration is React and React DOM 18.3.1, TypeScript 5.9.2
and Chromium Headless Shell 143.0.7499.4 on Linux x64.

The React Query probe requires a fresh client, a working object call,
and both old forms failing on the target. It covers development SSR.
The Axios probe tests TS2322 at both strict settings and two header keys
at an adapter boundary. Header loss on replacement predates the upgrade.
The Playwright probe checks removal and a scoped name assertion with
an excluded neighboring button. It makes no claim about full tree parity.
No package is tested in an arbitrary recipient. No claim follows for a
different manager version, browser, compiler setting or surrounding graph.
