# Concrete publication plan: Core 0.1.23 → MCP 0.2.35 → npm 0.2.32

This plan is prepared on 2026-12-09. It does not assert that any of these new
versions has been published. The exact final commits and wheel/archive digests
must be recorded from the new passing runs; no placeholder is a trusted pin.
No API-funded agent session is required for these steps.

## 1. Finish source corrections first

Merge each independently reviewed audit fix only after its exact-head checks
pass. Preserve the existing OS/toolchain matrix and terminal failure receipts.
Retain separate source SHAs for Core, MCP, npm and Playground.

Update MCP's bundled Core reference and submodule to the accepted Core commit,
then run its complete source and installed-wheel acceptance. A result from the
old Core pin does not qualify the new MCP wheel. The MCP artifact must expose
its bundled Core file inventory/content hash and Skill bundle identity.

## 2. Establish new native candidate evidence without publication

After the final MCP main CI completes, update only the candidate bindings:

| File | New observed identity required |
| --- | --- |
| `qualification/postmerge-cli/stage.py` | MCP main SHA, Core SHA, MCP run/artifact IDs, artifact ZIP digest, exact wheel digest, Core content hash, Skill bundle hash |
| `.github/workflows/postmerge-cli-qualification.yml` | Artifact download ID matching that exact accepted run |
| Any derived runtime qualification manifests | The same complete tuple, with retained previous receipts untouched |

Keep candidate version 0.2.32 and genuine previous version 0.2.31. Recheck
registry vacancy from the exact version endpoint rather than assuming a
missing dist-tag means that version is free. Do not edit stable
`ci/mcp-release.json` or `bin/posix-requirements.txt` at this stage.

Run the existing four native targets: Windows x64, Linux x64, Linux ARM64 and
macOS ARM64. Preserve offline installation, all normal client smoke checks,
Skill activation, real previous → candidate → previous lifecycle, configuration
recovery, launcher ownership and host policy controls. The aggregate must bind
all four archives and receipts to the same source tuple. A cancelled target,
missing receipt or failed live gate leaves the candidate unqualified.

Retain source-security and runtime-package vulnerability scans. Update a
reviewed scanner exception only after reviewing the actual changed finding;
never copy a previous source hash to authorize new code.

## 3. Publish and read back Core and MCP

With their original release acceptance complete, create the next ordinary
Core and MCP release tags on the exact accepted main commits and let the
normal release workflows publish. Keep old immutable releases and their tags.

For each new release, read back its actual assets, release manifest and digest
records. Verify release identity, byte hashes, embedded Core pin and normal
installation origin. The MCP 0.2.35 wheel to place in npm's release lock must
be the immutable published wheel, not an Actions candidate with the same
version string. Record all asset SHA-256 values and completed workflow URLs.

## 4. Generalize current-release verification without erasing Stage A

The existing guard hard-codes Stage A's source tuple and rejects any later
release. Prepare a small independent refactor first, then add the new tuple
only after step 3 supplies verified publication evidence:

- Preserve the exact historical `STAGE_A` version/MCP/Core tuple. Its original
  R01/R02 test source identities remain unchanged.
- Introduce a reviewed allowlist of accepted **published** releases keyed by
  version. Every entry binds MCP commit, bundled Core commit and the actual
  immutable wheel SHA-256. Initially the only entry is the already published
  0.2.34 wheel with SHA-256
  `38bf385854cedb97734d5f86d38803d2bba49ce106a1e36d3bded2b89cabc5ad`.
- Derive the permitted release URL/tag from the selected accepted version.
  Unknown candidates, a wrong commit/Core pin, a different well-formed hash,
  file origins, editable installs and conflicting `direct_url.json` hashes
  must remain rejected.
- Keep `PYTHONPATH` refusal, installed module origin, payload checks and Core
  inventory verification. The existing native candidate acceptance separately
  compares installed bytes with the retained original wheel; do not replace
  that stronger check with a mutable installed `RECORD` alone.
- Add the final 0.2.35 tuple only after readback. A workflow artifact or a caller
  supplying the expected version cannot add itself to the published allowlist.

A separate local proposal was prepared as `build/release-guard-proposal.patch`.
It is not applied to the audit source fixes. It generalizes only the accepted
release selection, keeps Stage A intact, and initially admits only 0.2.34.
Its 12 focused guard/candidate identity tests pass. It contains no guessed
0.2.35 commit or digest.

The shared guard is used by `test_knowledge_editions.py`,
`verify_signed_candidate.py`, `verify_public_data.py` and
`qualify_installed_release.py`. The last script intentionally replays the
original Stage A R01/R02 scenarios; clarify its documentation when those same
retained regressions are run against the newer release. Its retained test
sources are historical anchors, not pins to replace merely to obtain green.

Historical `stage-a-release-readback.yml`, immutable 0.2.31 archive identities,
the 0.2.33 legacy reader and their hash checks remain the historical controls.
Do not overwrite old reports with current-release results. Keep the separately
accepted knowledge-only reader's authority separate from runtime publication.

## 5. Prepare the separate npm 0.2.32 release PR

After step 3, update these current delivery inputs together:

| Input | Required change |
| --- | --- |
| `package.json` | CLI version 0.2.32 |
| `ci/mcp-release.json` | Verified immutable MCP 0.2.35 tag, URL, source SHA, Core SHA and actual wheel SHA-256 |
| `bin/posix-requirements.txt` | The exact same immutable MCP URL and hash; retain all other locked distributions/platform hashes |
| `.github/workflows/windows-package.yml` development checkout | Exact new accepted MCP source; its release path must continue to consume the published wheel |
| Current release readback contract | Add the verified new publication to the reviewed allowlist, keep Stage A |
| README/USERGUIDE examples and installation-doc checks | Describe the actual new archive/version and delivered behavior; preserve historical limitations as release history |
| New release evidence directory | Exact source tuple, completed run links, all native archive hashes, scans and installed receipts |

Run the normal release checks on this exact PR head. Do not count the previous
candidate archive hashes as identical to newly built release tarballs; bind
the actual final bytes again. In particular retain all four native archives,
all three supported client setup/Skill smoke checks, installed v2/v3 and
legacy compatibility, offline/private-routing controls and published-source
security scans.

## 6. Publish the exact tested npm bytes and complete readback

After the release PR has passed and merged, create `npm-v0.2.32` on its exact
accepted commit. The ordinary trusted-publishing workflow must publish the
same tested tarball, verify registry integrity/provenance, install it from a
clean cache, exercise the registered MCP and run genuine 0.2.31 → 0.2.32 →
0.2.31 rollback checks. Keep the full POSIX native readback matrix.

The final acceptance report must distinguish:

1. source merged;
2. native candidate qualified;
3. immutable Core/MCP assets published and verified;
4. npm tarball published and read back;
5. ordinary user installation verified.

An npm upload followed by a failed installed readback is a published release
with an unresolved acceptance failure. Preserve that status and its receipt;
do not call it GO or silently retry to erase the failure.
