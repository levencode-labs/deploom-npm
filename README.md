<div align="center">

<img src="assets/product-hero.jpg" width="1200" alt="Levencode Labs Deploom npm — cross-platform setup, local runtime and advisory snapshots" />

# Deploom npm

**Install the DepLoom MCP server and upgrade Skill on Windows, Linux, and macOS.**

[Quick start](#quick-start) · [По-русски](https://github.com/levencode-labs/deploom-npm/blob/main/README.ru.md) · [Windows setup](#windows-installer) · [Linux and macOS](#linux-and-macos) · [Offline setup](#offline-setup) · [Diagnostics](#check-an-installed-client) · [Public data](#public-data) · [Releases](https://github.com/levencode-labs/deploom-npm/releases?q=npm-v) · [Levencode Labs](https://github.com/levencode-labs)

</div>

DepLoom helps a coding agent upgrade npm dependencies. The MCP server produces a plan with exact versions and compatibility constraints. The upgrade Skill guides the agent through the changes and project checks.

## Quick start

The examples target CLI 0.2.51, MCP 0.2.54 and Skill 2.0.51.
MCP bundles Core 0.1.27 at commit `acae4bf3382777e6b04407efe50aa0fe9a37f60e`.
Check `npm view @levencode/deploom dist-tags` for the current stable version
and the [release list](https://github.com/levencode-labs/deploom-npm/releases?q=npm-v)
for available archives. Run the unversioned setup command outside a checkout
that already provides DepLoom to avoid selecting a local copy.

1. On Windows or Linux, use Node.js 22 or later with npm. Run this from a terminal for Codex, or replace `codex` with `claude` or `opencode`. On Apple Silicon, use the [pinned macOS install](#linux-and-macos).

   ```sh
   npm exec --yes --package=@levencode/deploom -- deploom setup codex
   ```

   In Windows PowerShell, use `npm.cmd` if the PowerShell shim is blocked. See the [platform details](#windows-installer) and [offline setup](#offline-setup).
2. Restart your agent and open a branch of an npm project with Vite and a `package-lock.json`. Send this request.

> Use the deploom-upgrade skill. Plan an upgrade of vite to the latest compatible patch in its current minor line. Show the exact versions, files and checks. Keep the project unchanged while planning.

Before applying a single-manifest plan, ask which workspaces declare the package, including peer ranges, and how each provider resolves in the lockfile. A ready draft can cover just one manifest. If the plan omits counts, check the manifests directly.

Investigate unknown security ratings before installing. An OSV malware advisory (`MAL-…`) can have no severity score. Stop installation and lifecycle scripts until the affected version is removed or replaced and the resolved tree has been checked again. Older clients may only show `MISSING_SEVERITY`.

For Yellow or Green, audit the final lockfile including transitive dependencies. The `postPlanGoal=feasible` projection covers direct dependencies. State whether freshness was measured using installed versions or the minimums in `package.json`.

When the scope is right, ask the agent to apply the agreed blueprint in your branch, verify the installation and peer dependencies, and run the project's usual checks. Review the manifest and lockfile diff, the installed version and the check results. Optionally ask for a vulnerability audit with unknown coverage called out.

[Version history](https://github.com/levencode-labs/deploom-npm/releases?q=npm-v)

## Windows installer

**Requirements**

Windows x64, Node.js 22 or later with npm, and a supported client. Setup copies the runtime to a versioned directory under `%LOCALAPPDATA%\DepLoom\public`. The installed MCP keeps working after npm clears its download cache.

To install the stable release from npm, run this command in PowerShell. The example configures Codex. Use `claude` for Claude Code or `opencode` for OpenCode.

```powershell
npm.cmd exec --yes --package=@levencode/deploom -- deploom setup codex
```

## Offline setup

Copy the `.tgz` from the [Windows release](https://github.com/levencode-labs/deploom-npm/releases/tag/npm-v0.2.51) to the target machine. Open PowerShell in the directory containing the archive. The same command works with an empty npm cache.

```powershell
npm.cmd exec --offline --yes --package=./levencode-deploom-0.2.51.tgz -- deploom setup codex
```

Restart the client after setup to load the server and discover the Skill.

## Linux and macOS

Use Node.js 22 or newer with npm. The Linux builds target glibc on x64 and ARM64. First setup from the npm registry downloads a private CPython interpreter from GitHub and hash-checked packages from PyPI and the DepLoom MCP release.

```sh
npm exec --yes --package=@levencode/deploom -- deploom setup codex
```

For offline Linux setup, download `deploom-linux-x64` or `deploom-linux-arm64` from the [release assets](https://github.com/levencode-labs/deploom-npm/releases/tag/npm-v0.2.51). Run this in the archive directory with the matching filename.

```sh
npm exec --offline --yes --package=./deploom-linux-x64-0.2.51.tgz -- deploom setup codex
```

On Apple Silicon, install the last release verified for macOS from npm by exact version. Use the same version pin each time you invoke the CLI through npm.

```sh
npm exec --yes --package=@levencode/deploom@0.2.48 -- deploom setup codex
```

For offline setup use the [macOS release archive](https://github.com/levencode-labs/deploom-npm/releases/tag/npm-v0.2.48).

```sh
npm exec --offline --yes --package=./deploom-darwin-arm64-0.2.48.tgz -- deploom setup codex
```

Maintainers can run [Build and verify the macOS npm archive](https://github.com/levencode-labs/deploom-npm/actions/workflows/macos-package.yml) manually on a release tag. The workflow qualifies, scans and attests a separate `.tgz` in the `verified-macos` artifact. The npm `latest` channel tracks Windows and Linux.

Bundled Python commands such as `deploom-workspace` find the interpreter relative to their installed location on Linux and macOS. They continue to work after setup moves the runtime out of its temporary directory, including when the path contains spaces.

Use `claude` or `opencode` in place of `codex` to register another client. Keep running Node.js on its native architecture. Intel macOS, Alpine/musl and Windows ARM64 are outside this release's supported matrix.

## Investigate a blocked update

For a supported React 18 to 19 migration, request a [peer review](https://github.com/levencode-labs/deploom-mcp/blob/v0.2.54/docs/WORKSPACE_GOAL_REQUEST.md) to compare a coordinated upgrade with deferring the change. Review alone never authorizes edits.
If npm changes unrelated packages, [repeat resolution offline](https://github.com/levencode-labs/deploom-mcp/blob/v0.2.54/docs/LOCK_DRIFT.md) with the original manifest. A matching change still needs review.
For a trusted npm project, [review an isolated trial](https://github.com/levencode-labs/deploom-mcp/blob/v0.2.54/docs/WORKSPACE_GOAL_REQUEST.md#review-a-lint-configuration-migration) before installation. With `--lint eslint`, check disabled rules, severity reductions and changed options for each file. A missing warning alone does not establish a fix.

Use [compare-advisory](https://github.com/levencode-labs/deploom-mcp/blob/v0.2.54/docs/WORKSPACE_GOAL_REQUEST.md#check-one-transitive-advisory-on-this-platform) to check the installed copies of one npm package against one advisory in a trusted local OSV edition. Review incidental lock metadata with `verify-trial --review-lock-drift` before approving any trial.

For installed npm workspaces with the same members, compare all affected copies and inspect their parent paths. This check does not install workspace updates.

When npm rejects a migration, review alternative targets and their impact on local code. A wider update needs separate approval and a fresh installation check.

Request `inspectPackages` to trace JSX uses through local named re-exports and simple wrappers. Review the reported paths in the source before editing. The syntax check cannot prove runtime behavior.

Use artifact-gaps to locate missing npm lock evidence. Review proposed lock changes and their consumers before a disposable installation. For large codebases continue migration-help with the returned local token.

For a rejected offline npm trial, inspect conflictChain and any peerConflict. Use replan --discover-related to test a bounded alternative. Check missing metadata before concluding that versions conflict. Inspect discovery.parentSearches for the locked adapter, candidates and search limits. A retained pin only rules out this particular repair in the examined versions.

Before accepting a tool update, [compare ESLint, Stylelint or Vitest reports](https://github.com/levencode-labs/deploom-mcp/blob/v0.2.54/docs/CHECK_COVERAGE.md) to catch missing files or tests even when both runs succeed.

## Check an installed client

With CLI 0.2.51 on your PATH, inspect the selected profile and optionally look up one exact transition. On Windows and Linux, prefix commands with `npm exec --yes --package=@levencode/deploom --` when you run through npm. On macOS, use the exact package version listed in [Linux and macOS](#linux-and-macos). Fetching the CLI itself can require network access.

```sh
deploom diagnose --client codex --json
deploom diagnose --client codex --json --package react-dom --from-version 18.2.0 --to-version 18.3.1 --manager npm
```

Use `--client claude` or `--client opencode` for another profile. Select a client explicitly when active versions differ. Compare the CLI version with the active MCP, bundled Core and distributed Skill, especially after rollback. Whether the client loaded the Skill remains `NOT_OBSERVED`. The MCP tool `get_installed_state` checks the connected server directly. Diagnostics read local data without refreshing it or executing project code.

The exact query requires a compatible runtime such as MCP 0.2.54. Supply the package and both versions together. The manager defaults to `npm` and also accepts `pnpm` or `yarn`. Read `knowledgeQuery.diagnosis.code` in the JSON report.

| Code | Meaning |
|---|---|
| `VERIFIED_NO_MATCH` | The verified local data has no matching record for this request. |
| `MISSING_DATA` | The required data is unavailable. |
| `EXPIRED` | The signed publication window has ended. |
| `UNSUPPORTED_SCOPE` | The requested scope is outside the enabled coverage. |

Check signature, freshness, completeness and scope separately. A failed refresh can leave a valid local copy usable. The [diagnostics guide](docs/INSTALLED_STATE.md) explains the source-specific next steps and exit codes.

## Updates and rollback

Rollback restores the registered client runtime. Package scripts can also write outside the project or contact external services. Those effects require separate recovery. To switch back to the previous version retained for that client, run `deploom rollback codex` from an installed CLI. Setup installs the server. To install or refresh the shared public npm advisory snapshot, run `deploom cache refresh`. The client fetches fixed public URLs, verifies the snapshot locally and retains the previous working data if refresh fails. Refresh it again before its seven-day freshness window expires.

Run `deploom cache status` to inspect the local OSV snapshot. This read-only command checks the installed database's size and digest against its local manifest and prints the edition and its UTC expiry. It works offline before client setup and honors `DEPLOOM_MCP_OSV_DIR`. Status is `fresh`, `expiring` during the last 48 hours, `expired`, `missing`, or `invalid`. The last three return exit code 1. For a custom directory, its owner supplies and refreshes the snapshot. The installer's `cache refresh` updates the default shared cache.

### Interpreting vulnerability coverage

The npm launcher selects a local OSV directory even on a clean installation. A fresh, conclusive assessment ends the advisory check. When coverage is missing, the public planner can query npm's Bulk Advisory endpoint for an independently confirmed public package and exact version. The public wheel uses direct anonymous HTTPS for this check. When npm explicitly marks metadata public and offers a cookie, the client discards the cookie and uses the response only for that advisory lookup. Missing identity, conflicting lockfile evidence, an unavailable registry or an inconclusive response leave the result `UNKNOWN`.

The planner can also use the public npm metadata it already fetched for planning. If an anonymous response directly from `https://registry.npmjs.org` confirms the name and exact version, the planner can report zero known findings when the fresh snapshot has no matching advisory. For example, `clsx@2.1.1` can be assessed even in an edition containing no entries for `clsx`. In this case the row reports `publicIdentitySource: NPM_PUBLIC_PACKUMENT`, and the advisory check makes no additional network request. A registry mirror, a system proxy or metadata for another version cannot establish this identity.

On Windows, run these commands from the directory containing the official release archive, then restart Codex. The second command downloads the shared snapshot and requires internet access.

```powershell
npm.cmd exec --offline --yes --package=./levencode-deploom-0.2.51.tgz -- deploom setup codex
npm.cmd exec --offline --yes --package=./levencode-deploom-0.2.51.tgz -- deploom cache refresh
```

Hosts can still set `DEPLOOM_MCP_PUBLIC_NAMES` to comma-separated exact npm names whose public identity they have independently verified. For mixed projects, declare private scopes such as `@internal` in `DEPLOOM_MCP_PRIVATE_SCOPES`. Since CLI 0.2.32, private scopes take precedence over public names. Hosts still running 0.2.31 have known private-routing gaps, including native audit. Enforce host egress policy before using that version on a private inventory.

For corporate fallback from a local snapshot, the host enables `DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE=1` and sets both `DEPLOOM_MCP_REGISTRY_ADVISORY_SOURCE` and `DEPLOOM_MCP_CORPORATE_ADVISORY_SOURCE` to the approved corporate HTTPS registry used by the plan. For private scoped registry dependencies, the host also grants metadata access by setting `DEPLOOM_MCP_ALLOWED_PROJECT_REGISTRY` to that registry. A package omitted from its bulk response has unconfirmed coverage. A direct dependency plan and a full lockfile audit can have different totals. Compare identical exact package–version pairs and use the same counting unit for both sources.

After setting up a CLI version with the coverage diagnostic, run it against the saved Draft result. Keep the original `plan.json` beside `result.json`.

```sh
deploom diagnose-coverage path/to/result.json
```

To replay older rows, pass `--snapshot-dir path/to/osv` explicitly and supply the original host scope and public-name settings. The command checks the snapshot identity against the saved run. Add `--inventory path/to/canonical-yarn-inventory.json` to count identical package–version pairs in the saved Yarn inventory, or `--focus package-name` to show reasons for one dependency. The command runs locally using the installed runtime for that CLI version.

## Collective migration knowledge

DepLoom uses **signed v2 and scoped v3 editions of one knowledge base** built
from independently reproducible public migration fixtures. It stores broader
breaking changes, codemod guidance, package incompatibilities, playbooks and
known failure modes. The matching scope, negative controls, immutable proof
and recipient verification requirements accompany each item. An item with a
matching major line is only a candidate, never proof for an untested version.

**Users do not submit telemetry, code, migration observations, PRs, or recipes.**
There is no public-contribution or data-only auto-merge workflow in this
branch. The older signed v1 snapshot is kept as a fixed compatibility fallback,
but it is not the knowledge corpus developed by the factory. The signing
private key remains in the protected publisher environment, never in agents.

The [v2 protocol](docs/KNOWLEDGE_CACHE_V2.md) describes the signed index and shards. [Scoped v3](docs/KNOWLEDGE_CACHE_V3.md) records what was verified. A matching signature alone does not make expired data usable.

MCP 0.2.54 supports the optional [signed v4 edition](https://github.com/levencode-labs/deploom-mcp/blob/cfb15ef75d4b9664ff5aaead319c6f829b56cfa3/docs/typed-knowledge.md). It checks recipe conditions against local project evidence. Before the first download, `sources.knowledgeV4` in `deploom diagnose --json` normally reports `NOT_CONFIGURED`.

To opt in, set `DEPLOOM_MCP_KNOWLEDGE_V4=1` for one explicit refresh with network access. For example, with the CLI on your PATH in a POSIX shell, run the following commands.

```sh
DEPLOOM_MCP_KNOWLEDGE_V4=1 deploom cache refresh
deploom diagnose --client codex --json
```

In PowerShell, run `cmd.exe /d /c "set DEPLOOM_MCP_KNOWLEDGE_V4=1&& deploom.cmd cache refresh"` and then `deploom.cmd diagnose --client codex --json`. Select the client you set up with CLI 0.2.51. Refresh uses the running CLI, while diagnosis reads the active client profile. After a rollback, check that the selected profile runs MCP 0.2.36 or later. Look for `READY` under `sources.knowledgeV4`. Subsequent explicit refreshes include an existing v4 database even without the flag. Diagnosis reads local data only. An `UNKNOWN` condition means the plan still needs project evidence.

The generated coverage map ([English](docs/COVERAGE.md), [Русский](docs/COVERAGE.ru.md),
[JSON](docs/coverage-map.json)) separates records, distinct recommendations, exact transitions,
manager support and explicit evidence levels. It binds platform and browser claims to retained
qualification receipts. Prepared, published-export and installed-local states remain separate;
record counts do not measure compatibility of arbitrary projects. CI rejects a stale map.


## Public data

Run `python cache/build_osv.py build/osv` with Python 3.12 or newer to create an index from the public npm ecosystem export. The output includes the compressed SQLite database and its versioned manifest. The publisher refreshes this public export daily; it does not read a user's project, lockfile, or private package names. Knowledge admission remains a separate reviewed, signed publication process.

CI runs the cache tests with the exact consumer and hash-locked dependencies from `.github/actions/setup-cache-consumer`. This includes the synthetic OSV export, deterministic shard digests and counts, duplicate-ID rejection, invalid-proof negatives, and signed-edition compatibility. Use that environment for `python -m unittest discover -s cache -v` and `python cache/coverage_map.py --check`.

### Disable shared cache updates

Set `DEPLOOM_MCP_LOCAL_CACHE_ONLY=1` in the MCP server's environment and restart the client. Starting with CLI 0.2.32, this keeps verified local migration records available within their signed freshness window. The 0.2.31 launcher also disabled shared knowledge. If a user or administrator explicitly sets the external-evidence disable flag, the new launcher preserves that choice. Manual refresh is blocked in a CLI with the same cache-only environment. Offline OSV coverage depends on the local edition and its expiry.

When the host permits external evidence and the OSV snapshot has a coverage gap, the planner can send a package name and exact version to npm's Bulk Advisory endpoint only after verifying the version against anonymous public npm metadata. A completed zero-finding assessment needs no second query. Set `DEPLOOM_MCP_PUBLIC_ADVISORY_FALLBACK=0` to disable those public advisory requests.

`DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE=1` also restricts evidence sources, but disables shared-knowledge reads unless `DEPLOOM_MCP_RECORDS_MIRROR_ONLY=1` selects an approved mirror. Declare private scopes with `DEPLOOM_MCP_PRIVATE_SCOPES`; those scopes override public-name evidence. These settings govern DepLoom evidence access, not all traffic from npm, installation scripts, or project commands. Configure the variables in the client-launched MCP process as well as any shell used for CLI commands.

## Release checks

The release checks verify the CPython archive, the official MCP distribution, the locked dependencies and the resulting Windows npm tarball. The release workflow pins the official MCP wheel in `ci/mcp-release.json`, tests the packed bytes on Windows, and publishes the same archive to npm using the `latest` tag for stable versions and `next` for prereleases with GitHub OIDC. A second Windows runner checks the npm download and the exact-version install before the GitHub release publishes `upstream.json` and the tarball for downstream import. To run the installation test on Windows with the three clients on PATH, use `ci/test-install.ps1 -Tarball <archive> -Work <new-directory>`.

Installation coverage exercises Codex, Claude Code, and OpenCode; POSIX package checks retain their platform matrix. The published-version regression runs `ci/test-registry-rollback.ps1 -Previous <exact-version> -Current <exact-version> -Work <new-directory>` on Windows and verifies the registered Codex MCP after initial setup, update, and rollback. This registry rollback test covers Codex; it does not claim rollback coverage for all three clients. Release acceptance requires both package checks and the published-byte/provenance verification.

Workflow actions are pinned to reviewed full commit SHAs with Node.js 24 action runtimes, including the action nested in the Pages upload composite. The Node.js and Python versions used to test packages and historical migration fixtures remain independently pinned; updating the action runtime does not narrow that compatibility matrix.

Semgrep scans the installer and exact Core and MCP revisions. Trivy scans the four unpacked runtimes and checks that it recognized the installed Python and npm package versions. High or critical findings and unreviewed security rules block publication. The source report also lists variable subprocess calls for audit.

## License

The installer and first-party data tooling use the [Apache License 2.0](LICENSE). Runtime components retain their upstream licenses. Installation and redistribution of the Windows binaries are offered subject to the [CPython Windows binary conditions](https://github.com/python/cpython/blob/3.13/PC/crtlicense.txt). Distributors and external users must agree to those terms for the Microsoft code delivered with the Python interpreter. The package contains the complete original terms in `runtime/LICENSE.txt` and `THIRD_PARTY_NOTICES/CPython/LICENSE.txt`.

The two Visual C++ runtime files included with CPython are distributed unchanged as part of that interpreter. The Z3 binaries are built from the pinned Z3 source with MinGW-w64. Their source identity, compiler notices and GCC Runtime Library Exception are included under `THIRD_PARTY_NOTICES/z3-solver/`. The Windows integration includes the pywin32 components used by the MCP. The optional Pythonwin GUI and Exchange MAPI extensions are omitted.
