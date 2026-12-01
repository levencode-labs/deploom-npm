# Pre-Codex fixture installer source review

The original source scan on PR #184, source
`7c1e719b28786ee4f87b829ccda02509091ca3cb`, failed with one new finding:

- [Workflow 46619929838](https://github.com/levencode-labs/deploom-npm/actions/runs/46619929838), job `142546673330`.
- `ci/install_precodex_fixtures.py:22`, rule `dangerous-subprocess-use-tainted-env-args`.
- The nine native consumer jobs on that same source passed in
  [workflow 46619929787](https://github.com/levencode-labs/deploom-npm/actions/runs/46619929787).

The installer intentionally runs npm in a selected fixture directory. The
initial implementation checked the case name but obtained arm paths from the
retained case manifest without a separate literal path allowlist. No shell is
used. This was an additional boundary to make explicit before accepting the
scanner finding as reviewed.

The corrected helper uses a literal list of the nine cases and their twenty
fixture directories (including shared tools), rejects a different manifest arm
list or toolchain, resolves each selected arm directly beneath the fixture
root, and rejects symlinked roots, arms and package inputs. It constructs only
the fixed npm `ci` argument vector, with strict engines/peers, disabled lifecycle
scripts and a 300-second timeout. The same peer omission policy applies to all
three React Testing Library arms. The separate Node/npm version probes use
literal command names and `--version` with a 15-second timeout.

The root reviewer independently examined the argument handling and requested
the literal path and containment checks. The accompanying tests reject unknown
case names, traversal/absolute/option-like arm strings, extra cases and symlink
escapes before spawning a process. They also check the strict arguments and
constant peer policy.

`ci/reviewed-process-calls.json` records only the exact corrected helper SHA-256
and this one rule. The Semgrep rules, evaluator, scan inputs and error gate stay
unchanged. A subsequent helper edit invalidates that review. The CI-selected
PATH and reviewed npm dependency archives remain explicit execution inputs;
this helper is not a binary sandbox or a claim that arbitrary dependencies are
safe. It does not publish packages or call a model API.
