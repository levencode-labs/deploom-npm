# Conditional migration study

This branch keeps the signed corpus, installer, release tags and production
reader unchanged. The research reader in `conditions.cjs` accepts an explicit
single-file sample and a proposed transition. It can prompt review of up to
eight lexical sites. The caller must establish the exact manager version and
rule out local aliases. Only a pinned TypeScript parser reads the sample.
No project imports, plugins, scripts or module resolution are involved.
The scanner never upgrades signed applicability or asserts failure. Unknown
includes dynamic calls, unsupported bindings, ambiguous profiles and files
outside the size or syntax limits. A clean sample cannot prove project safety.

## Installed fixtures

Use Node 24.18.0, npm 11.16.0, pnpm 10.11.0 and Yarn Classic 1.22.22.
The [workflow](../../.github/workflows/k1-research.yml) runs each manager
independently on Ubuntu. All 12 lockfiles and the executable probes are retained in
[fixtures/k1-profiles](../../fixtures/k1-profiles). Replay into a new
directory with `node research/k1/matrix.cjs /tmp/k1 npm replay`, substituting
the manager as needed. Discovery refuses to replace an existing pin. The
workflow shows how to supply the pinned headless Chromium binary and run the
controls. Each arm checks its lock and all direct installed versions.

| Library | Older control | Base | Target | Other target |
| --- | --- | --- | --- | --- |
| @tanstack/react-query | 4.35.7 | 4.36.1 | 5.75.5 | 5.75.4 |
| axios | 0.22.0 | 0.23.0 | 1.21.0 | 1.20.0 |
| @playwright/test | 1.56.0 | 1.56.1 | 1.57.0 | 1.58.0 |

All arms hold React and React DOM at 18.3.1, TypeScript at 5.9.2, and
Chromium Headless Shell at 143.0.7499.4. The same browser isolates API changes
across runner versions. Each probe imports only its own tested library and
the indicated supporting runtime. No inference about untested versions follows.

* React Query in development SSR with initial data and disabled fetching.
  The two v4 arms render positional calls and fetch the local value. On both
  v5 arms the hook throws and the positional fetch rejects for missing queryFn.
  The object form works in all arms. The test clears the cache, checks the
  intended key and excludes a decoy key. Hydration remains untested.
* Axios with ES2022, Bundler resolution and both strict settings. Replacing
  the headers object drops a caller header on all four versions. TS2322 is
  new in the tested 1.x arms. Updating AxiosHeaders with set preserves both
  keys at a local adapter. The old arms use a spread to preserve the caller.
  There is no live HTTP request.
* Playwright exposes page.accessibility.snapshot in the two 1.56 arms.
  It is absent and the call throws on the two newer versions. A scoped
  ariaSnapshot includes Save and excludes the adjacent Outside button in
  every arm. That validates a narrow name check only. An accessibility audit
  and a full accessibility tree have different requirements.

Nine positive syntax samples and 114 refusal controls cover aliases,
shadowing, rest parameters, unsupported versions and managers, size, malformed inputs and
safe forms. Three separately pinned public files from Docmost, vue-element-admin
and react-dropzone are checked by SHA-256. All three original inputs abstained.
One in-memory seeded change per file produced the intended review prompt.
These are counterfactual source tests. No upstream defect or upstream install
is claimed. The react-dropzone source is also from a holdout repository.
None of these controls is scored as an extra holdout success.

## Public receiver comparison

The two [installed](../../knowledge/review/receiving-20261213/REPLAY.md)
wheels use the production key and the same fresh signed v4 revision 139.
The comparison uses the [original rubric](../../knowledge/review/receiving-20261213/RUBRIC.md).
The 384 pinned root files were read from public commit URLs and checked
against the frozen hashes. The independent JS oracle reproduced checked.jsonl
byte for byte. Only base inputs went to the installed handler. No receiver
was installed or executed. The benchmark excludes network calls.

With the receiver directory reconstructed per REPLAY.md and a verified site
containing v4, use a separate interpreter for each published wheel. Install
the hash locks at npm-v0.2.50 and npm-v0.2.51 respectively.

```sh
"$OLD_PYTHON" research/k1/measure.py "$RECEIVER" "$SITE" "$OUT/old"
"$NEW_PYTHON" research/k1/measure.py "$RECEIVER" "$SITE" "$OUT/new"
python3 research/k1/compare.py "$OUT/old" "$OUT/new"
```

[Measured results](paired.json) on Linux with Python 3.13.5 cover 75 changes
from 40 public projects and 285 direct upgrades. Both versions returned 75
trusted batches, 69 useful cases, 58 fully covered cases, and 43 cases with
a useful required-edit decision. No gains, losses or false recommendations
under the rubric. Exactly 31 of 42 retrieved cards retained UNKNOWN
applicability. Separately, 284 of 285 component diagnostics had UNKNOWN
status. A correct bounded declaration check can still earn rubric credit.
Both serialized response files have the same digest. Nearest-rank p95 for
handler wall time was 954.27 ms vs 993.47 ms. UTF-8 response text p95 was
15,467 bytes for both. One pass in that order cannot establish a latency
regression. Timings exclude scoring and mirror setup.

None of the 285 direct upgrades matches one of these three exact pairs.
The comparison measures release stability. It provides no estimate of the
new conditions' benefit. A separate exact-pair check with installed 0.2.54
returned three npm cards with UNKNOWN applicability and no exact match on
pnpm or Yarn. The research branches confer no new signing or delivery authority.

## Additional checks

A [repeat measurement](paired-repeat.json) with the same handler wrapper
reproduced the exact response digests and decisions. Its p95 was 1,058.75 ms
on 0.2.53 and 996.01 ms on 0.2.54. The timing difference changed direction.

[Independent public sites](public-sites.json) lists the first four pinned
public TypeScript results per search for positional useQuery, interceptor
header replacement and page accessibility snapshot. We retained all twelve
files, including examples in documentation. They were selected by syntax
after the research reader was written. Review the listed line numbers
against the source. The tool found 11 React Query sites across four files,
one Axios site and two Playwright sites, for seven files with review prompts.
The other five abstained. Those include type assertions, class properties,
examples inside strings and a nested page object. The small reader misses
real uses outside the supported binding shapes. These observations measure
neither prevalence nor the probability of breakage. The version and manager
context in this check is hypothetical. The CI job checks each file digest
before parsing the text and does not execute the projects.
