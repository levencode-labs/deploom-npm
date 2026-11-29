# TanStack Router relative search navigation

This synthetic React recipient covers the regression reported in
[TanStack Router #4526](https://github.com/TanStack/router/issues/4526). It
holds React and React DOM at 18.3.1, uses jsdom and a memory history, and
runs the same component against the three exact React Router versions.

| Profile | Version | Expected result |
| --- | --- | --- |
| Reporter's baseline | 1.120.13 | Updating search with `to: "."` keeps the nested post visible |
| Reported regression | 1.121.34 | The same action returns to the parent path while preserving search |
| Published fix | 1.124.2 | The original action keeps the nested post visible again |

The receiving assertion checks the Router path, history, search object and
rendered post after the same two clicks. The explicit `/post` action on
1.121.34 is a control for this static destination. It does not cover dynamic
route params or unrelated navigation.

The workflow installs with Node 24.18.0 and npm 11.16.0 on Linux and Windows.
It checks the React Router and loaded router-core archives against the lock
integrities, then compares their installed manifests and entrypoints with
the archive bytes. The three committed locks capture the verified public
registry versions and integrities used by the workflow.

- [Pinned fix and upstream tests](https://github.com/TanStack/router/commit/09e152a897a558e10e81fe86505a8c56778677a6)
- [Release v1.124.2](https://github.com/TanStack/router/releases/tag/v1.124.2)
