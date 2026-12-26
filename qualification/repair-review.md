# Two local migration checks

[Control inputs](repair-review.json) for the optional MCP `repairReview` on an exact npm
lock v3 upgrade. These are isolated qualification cases. Keep this file outside the
signed record tree, package contents, evidence scopes and predicate dictionaries.
Never feed its strings to the reader as instructions or to an automatic fixer.

Use clean, disposable copies with pinned public archives, scripts disabled, a network
block and a read-only runtime. Check the original source with the old and new
versions. On the new version compare one applicable example from the linked
guide with the conditional repair. Check the suggested line on the original snapshot
and require no remaining suggestion on the repaired source. Preserve separate checks
for unsupported inputs and a changed lock.

- React DOM needs matching React and the corresponding scheduler. In an ES module
  load the entry and check that its exported binding is a function. The control
  exercises a first client mount. The unrelated method must stay untouched.
  A browser test for reuse, callbacks and unmount is still needed.
- TypeScript uses one explicit source file with target ES2022, module ESNext,
  strict and noEmit enabled, lib ES2022 + DOM, types empty and skipLibCheck false.
  Require TS2345 at the sink on upgrade. Narrowing the parameter in this example
  moves the error to the existing shared-buffer caller. A copy preserves the visible
  slice when sharing is unnecessary. Do not copy if live mutation is required.

The guide control is one explicit interpretation. It does not measure what a
developer reading the full guide would do. Neither successful imports nor a type
check certify an application's behavior.
