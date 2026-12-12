# CLI 0.2.33 before native qualification

## Reviewed inputs

The [MCP component workflow](https://github.com/levencode-labs/deploom-mcp/actions/runs/48946668937) passed all ten jobs on the annotated v0.2.36 tag. [Linux amd64](https://github.com/levencode-labs/deploom-mcp/actions/runs/48946668937/job/150545059283) pushed and pulled `ghcr.io/levencode-labs/deploom-mcp@sha256:2ff3c185cff5ccd9eecc72969e7bfe2b3fe560261952b3a0bcffdace0c7ff554`. See [component identities, asset hashes and source inventories](components.json) and the [public 0.2.32 readback](npm-032.json).

Before editing either installer lock, run the following from the integration of npm 12befbe63c6c69d25c7bd0f92bec57f3ffc13277 and main 928ec7f60a31616f0a354ba8c1c5b83b8a7f3b5b. The checked-in 0.2.33 locks intentionally invalidate a second generation from the finished tree.

```sh
python3 -B qualification/p123/read_components.py --channel wave2 > ../components.json
python3 -B qualification/p123/read_npm.py --commit bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8 > ../npm-032.json
python3 -B qualification/p123/prepare_wave2.py --npm-readback ../npm-032.json --mcp-readback ../components.json --output ../overlay
```

[Overlay hashes](prepare.json) bind both workflows and all four qualification scripts to the published artifacts. [Registry result](registry.json) records the explicit 404 for 0.2.33 and previous integrity at this observation only. CI checks again on the final source.

## Local cross-checks on Linux x64

- [44 Node CLI and packaging tests](node-tests.log), [Python tests and workflow lint](python-tests.log). Run Node on test/*.test.cjs. Use unittest discovery on qualification/postmerge-cli, qualification/postmerge-cli-wave2, qualification/p123, ci/test_installed_release_guard.py and ci/test_describe_release.py. The nested eight tests use synthetic inputs.
- In a new Python 3.13.5 environment, install with pip 26.3.1 using `--no-compile --only-binary=:all: --require-hashes -r bin/posix-requirements.txt` and run `python -I -B qualification/postmerge-cli-wave2/stage.py installed --published WHEEL OUTPUT` with the downloaded release wheel and no PYTHONPATH. [Archive comparison](installed.json) covered 324 entries. [Installed RECORD and origin verification](guard.json) covered 327 entries and 164 bundled Core files. The first local pip installation used the default bytecode compiler and the archive check rejected 288 extra .pyc files. The clean repeat uses the same no-compile policy as POSIX setup. The verifier stayed unchanged.
- [Offline diagnostic profiles](profiles-offline.json) use `qualification/p123/profile_readback.py CLI PLAYGROUND --published-wave2` with Python 3.13 -I -B, the published MCP wheel, the source CLI and [Playground](https://github.com/levencode-labs/deploom-playground/commit/2ae2d046a76c1927727374d3df5ac85235be9529). Synthetic profiles exercise selection, reported pins, terminal, JSON and UI projections. An empty cache must report missing knowledge. This probe does not start model sessions or establish actual client activation.

## Release boundary

Require independent checks on the PR and merged main, including all four native installs and rollback to public 0.2.32. The tag, registry publication, provenance and installed public readback follow separately. Signed v4 stays disabled pending a separate change after published reader acceptance. Existing legacy and data-only readers keep their own pins.

## Results for dc72fa621c7451a1e1a5f5dc0341d2f6273582e9

[Diagnostic readback](profiles-v3.json) used the same three synthetic selections with `--public-revision 105`. The explicit public refresh verified 1,551 records. Each profile found four matches for @testing-library/jest-dom 5.11.6 to 6.9.1 on npm. Runtime readiness is separate from the partial data status with OSV deliberately absent. The subsequent queries left the cache unchanged.

[Typed parity](installed-typed.log) ran the source producer with the real installed 0.2.36 wheel and historical 73e4bcc04ec2a2c3aa85008a94b3a6958a03012d legacy source. The isolated interpreter imported only ci and cache from the npm checkout, verified the installed release guard and ran ci/typed_edition_parity.py. All three editions had 1,551 records and 240 shards. The key was ephemeral. This result cannot authorize public v4.

### Review of the original scanner failure

[Job 150547582533](https://github.com/levencode-labs/deploom-npm/actions/runs/48947780312/job/150547582533) and [failure excerpt](source-scan-attempt-1.log) retain the initial failure. The pinned rules raised one new blocking finding at [benchmark line 214](https://github.com/levencode-labs/deploom-mcp/blob/435cd5be866336cc832aaa37163ba20cf8e58fff/benchmarks/measure_verified_knowledge.py#L214).

The local benchmark starts the current interpreter and its own file. Its argument list keeps the fixture path, profile and mode in separate positions. The worker validates both plan keys with argparse choices. The local interpreter, environment, checkout and fixture location are trusted. The corpus supplies package queries. The call has a 60-second deadline and uses no shell. Independent review of the fixed file and a simulation of 21 calls across the 3 × 3 plan confirmed these boundaries. Unknown profiles and modes were refused by argument parsing. The simulation never started benchmark workers.

The reviewed decision binds this path, rule, start line and file SHA-256. Different file bytes, path, rule or line block acceptance. A missing scan or scanner error also blocks acceptance. The initial unit test used absolute paths instead of the scanner's relative paths. The corrected fixture reproduces the actual scan layout. [Regression results](scanner-tests.log) cover that layout and previous whole-file reviews.

The first scan also reported two rule timeouts on iterative_migration.py. The new scan uses a 120-second per-rule timeout with the same pinned engine, rules, severity and targets. The 88 partial parsing and 62 internal matching diagnostics on workflow files limit automated shell analysis. For the new qualification workflow the reported partial parse at line 387 is a fixed PowerShell invocation of ci/test-clean-windows.ps1 with a runner-temporary archive path. The workflow passes actionlint. These checks do not establish full shell analysis coverage.
