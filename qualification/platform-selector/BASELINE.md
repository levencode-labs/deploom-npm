# Historical selector baseline repair

Run [46625713479](https://github.com/levencode-labs/deploom-npm/actions/runs/46625713479)
rejected all four selector legs at the installed Core identity check. The
selector fetched the older run `46302362732`, whose runtime contained Core
`ce9c95886b936c48373ae3e9dfb6f262accde947`, while the existing postmerge staging
selection required `725cce877300630f1ebf1d4fb4402bbc1687c168`. This was a mismatch
between qualification inputs; the expected Core guard remains unchanged.

The selector now uses the same already accepted historical source as the
installed signed-knowledge workflow: successful run
[46329701587](https://github.com/levencode-labs/deploom-npm/actions/runs/46329701587),
attempt 1, source `380c7f9a0f7c28c106e3aa2dab5cd9e8ba533394`. All four native jobs
and their real upgrade/rollback receipts passed in that run.

| Target | Artifact ID | Artifact ZIP SHA-256 | npm TGZ SHA-256 |
| --- | --- | --- | --- |
| Windows x64 | 15337996388 | `783e0996c8ce166eb70e685e91ab910307df3d3fbf06a8ec4f3c742f6a3ea359` | `cc5bb54a6d24be366e084de6beca45fa30e587a94ac6bf3ecfab13c343027bda` |
| Linux x64 | 15337278141 | `155bee405bfb2ff894ffc44720d71e4a104cf258b5823582704478348967c5e5` | `d32687a04b5a62011a0984506536281c5f858e3eb57eacb6f3514b2ec4b8c653` |
| macOS arm64 | 15337278125 | `6623d4f8c58d266d075915b487c3296257acc365c9513e8e10756c5af95e09fa` | `cf76b74f2d3bbe75d97b98845da089038a7d212d175df1dc7343181daa8f98e4` |
| Linux arm64 | 15337202368 | `e8760172fc3e9ca4308df320d4fa20de4fb1161b45ad350a5e20bab6d2cf4999` | `0875de51d6b256a9129e4618bef42fd8ba1fbbbe055b80a583dbc3ded12fa42d` |

Each downloaded ZIP and contained TGZ was hashed locally. All four staging
receipts bind MCP `0.2.35`, source
`0ff43ef1fcf4fdd050c75139c83bb3d633842dc2`, Core
`725cce877300630f1ebf1d4fb4402bbc1687c168`, and wheel SHA-256
`275cabb262e9192043f517f5c45cb2f66a0b168d400583d0a2a887a7e3c1810f`.
The actual wheel from artifact `15336928791` was separately downloaded and
checked against that digest and its embedded Core manifest. Its artifact ZIP
SHA-256 is `1ad79cebd082063b79b5f295aac889390da239d1e69fa4ea9da0ef37c7bf678d`.
The revised extractor also checks that staging identity against the existing
`stage.py` selection before deriving any platform package.

This repairs the historical selector baseline only. It does not qualify the
latest MCP/CLI code or the new current signed publication, and does not change
production release manifests. Fresh native archives and current-publication
checks remain separate requirements before closing the pre-Codex work.
