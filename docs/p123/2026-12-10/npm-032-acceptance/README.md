# DepLoom 0.2.32 · qualification record

Source [#204](https://github.com/levencode-labs/deploom-npm/pull/204) and its
[merge](https://github.com/levencode-labs/deploom-npm/commit/bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8)
have the same tree `6d9ef661f8dd6b1d9aa639805832c845a3517646`. Both runs use
the independently verified [MCP release](../npm-032/mcp-release.json). The
[release workflow](../../../../.github/workflows/publish-npm.yml) is a later
boundary. No registry publication or installed acceptance is implied by this record.

## Native qualification

| Revision | Four-platform receipts | Additional checks |
|---|---|---|
| [PR 7b4aca1](https://github.com/levencode-labs/deploom-npm/actions/runs/48528227549) | [Archive cross-check](48528227549/verified-platforms.json) | [Runs, jobs, digests, retention](checks-npm-7b4aca1e.json) |
| [main bac5bc7](https://github.com/levencode-labs/deploom-npm/actions/runs/48530061832) | [Archive cross-check](48530061832/verified-platforms.json) | [Runs, jobs, digests, retention](checks-npm-bac5bc7f.json) |

Both matrices completed all 10 jobs, including four original native targets,
real 0.2.31 → 0.2.32 → 0.2.31, recovery, negative controls, all client setups,
signed private data and vulnerability/secret scans. The Windows release archive
hash agrees between these runs. POSIX container hashes differ. See
[posix-archives.json](posix-archives.json) for per-file comparison and
[posix-diff/report.json](posix-diff/report.json) for the launcher and RECORD
differences. Do not transfer these archive hashes into the publication.
All 310 MCP files agree with the same published wheel. Direct invocation of
private pip wrappers outside the supported CLI is unsafe in a relocated tree
because some of those wrappers still encode a build path. [Follow-up #206](https://github.com/levencode-labs/deploom-npm/pull/206) is separate from this accepted source.

The [first Windows cache observation](48530061849/attempt-1/live-cache-receipt.json)
failed. The conditional GET for v1/cache.json returned the same 766 bytes under
a different ETag, followed by the same 64 signature bytes. Both match the signed
candidate. The [original failing step](48530061849/attempt-1/failed-step.log)
is preserved. The mechanism is UNCLASSIFIED. Empty 304 on both requests is
still required for each independent profile. [Comparison](warm-observations.json)
includes independent observations from [#202](https://github.com/levencode-labs/deploom-npm/pull/202)
and [#205](https://github.com/levencode-labs/deploom-npm/pull/205), neither of
which qualifies main. The unchanged main job was explicitly rerun after review.
[Attempt 2](https://github.com/levencode-labs/deploom-npm/actions/runs/48530061849/job/149101487809) passed. Both profiles produced two empty 304 responses. The original failure remains recorded independently.

## Signed data and next runtime

The [Pages deployment](https://github.com/levencode-labs/deploom-npm/actions/runs/48530061843)
completed all five jobs. The original signed candidate, installed acceptance
and public observations are preserved in [48530061843](48530061843), including the raw ZIPs.
[Observed public files](observed-103.json) match the signed candidate.
The published 0.2.35 and the separately approved data reader report READY.
The legacy 0.2.34 installed release and 0.2.33 reader separately checked the
[same signed data](legacy-034-103.json). All 1,551 records match. The two
freshness windows expire on 17 December 2026 at 10:59:53 UTC.
[Next MCP main](mcp-036/REPORT.ru.md) passed its own source and distribution
checks. Its Actions build remains separate from the future release.

## Reproduction and retention

Use the full npm repository on the recorded version. The evidence directory is
a standalone working directory for the verification scripts. Store Actions
archives as `<run-id>/<artifact-id>.zip` next to the extracted summaries and
keep their GitHub SHA-256 values from the corresponding checks file. Restore
the original ZIPs with GitHub Actions download before expiry. The per-job
`*-excerpt.log` files are selected assertion lines. Exact native receipts,
archive sizes and hashes are retained in Git without an Actions expiry.
The scanner archive retains pre-review classifications and follow-up observations.

```sh
python -B verify_ci_receipts.py /path/to/deploom-npm 48528227549 7b4aca1eef94a041d2b6fbf52c38d473ea9b714a
python -B verify_ci_receipts.py /path/to/deploom-npm 48530061832 bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8
python -B check_warm.py
python -B compare_archives.py
python -B posix-diff/check.py . /path/to/historical-0.2.31
python -B build_tag_zip.py /path/to/deploom-npm bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8 DepLoom-Tag-npm-0.2.32.zip
```

The ZIP build uses only the reviewed tag helper at the given commit.
The 17-case local harness uses a file-only test remote and simulates the two
origin URL lookups. Run it in an isolated directory with a full clone under
`work/npm-032` and a writable `research/release-032` directory. The Git tests
ran on Linux with pruning, mirror, extra push refs and followTags enabled.
The actual annotated tag requires the repository owner's authenticated Git.
