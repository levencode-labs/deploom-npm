# Public training cohort

A case represents a single upstream commit against its first parent. Each row
pins the repository, both SHA-1 commit IDs and SHA-256 digests of both manifests,
root manifests, lockfiles and, where relevant, Berry configuration. To inspect a
change, append the row's `project`, `/commit/` and `head` to
`https://github.com/`. No upstream script or package installation is needed to
check the cohort.

## Replay

Use Python 3.12.16, Git 2.56.1 and PyYAML 6.0.3. The optional network step fetches
the two recorded source revisions of each case into bare repositories.

```sh
python extract_training.py verify --fetch --sources /tmp/deploom-training-repos
python extract_training.py verify --sources /tmp/deploom-training-repos
```

For a replay without network access, provide cached bare repositories under
`--sources`, using the directory name `owner--repo` for each project. Verification
reads immutable Git objects, checks first-parent identity and reconstructs each
row, including the source hashes, without consulting an MCP response. A missing
object or changed expectation fails verification.

## Selection and boundaries

The discovery inputs in `training-heads.json` pin public default-branch tips.
For each complete checkout, `collect` examines up to 52 first-parent commits that
touched the root lockfile. The initial checkout used depth 300 or 120. Shallow
history can stop before 52 changes. Only one manifest can represent each
commit. Eligible inputs are the root manifest or, for Yarn and pnpm, up to
32 changed workspace manifests. The first 14 eligible commits per project
are ranked for coverage of the requested areas and joint changes. At most
eight remain per project. The frozen JSONL controls replay, independently of
subsequent upstream history. Discovery includes projects yielding zero cases.

npm resolution requires a matching direct declaration in the root lock entry
and a versioned registry node. pnpm resolution requires the manifest's own
importer with its declared selector. Yarn matches a direct descriptor and
version in the v1 or modern lock. The Berry linker comes from `.yarnrc.yml`
when declared, with `berry-default` explicitly distinguished. A missing stable
manager pin stays null. An engine range is a declaration, never a measured
Node runtime. Protocol aliases, ambiguous descriptors and non-stable versions
are excluded from the measured transitions.

`changes` lists the observed direct increases in this manifest, with an exact
version on each side. Each joint change counts once. `retained` lists selected
unchanged direct versions. The `directions` categories support training-gap
analysis and have no bearing on runtime applicability. A strictly within-major
case has no major change among its measured upgrades, even in a joint case.

The frozen expectation is the observed lock transition, including unchanged
versions. Script names under `expected.checks` exist on the target root but
were not executed during acquisition. A joint commit alone cannot establish
which peers must move, whether installation succeeds, or whether behavior
is preserved. The latter claims stay UNKNOWN until separately tested.
