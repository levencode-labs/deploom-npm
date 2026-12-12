# Published rollback and v4 reader approval

The [public registry and release readback](../npm-033.json) and [four native jobs](https://github.com/levencode-labs/deploom-npm/actions/runs/48953720910) use both released CLI versions. Every job restored the original installation after interruption, rejected invalid or changed state, verified the MCP 0.2.36 files after upgrade and launched the restored MCP 0.2.35 after rollback. The independent replay is a nonpublishing probe. Its scope label stays unchanged. The installed file count excludes pip’s regenerated RECORD.

| Target and job | Artifact | Installed files checked | Network observation |
| --- | --- | ---: | --- |
| [darwin-arm64](https://github.com/levencode-labs/deploom-npm/actions/runs/48953720910/job/150566701087) | [ZIP](https://github.com/levencode-labs/deploom-npm/actions/runs/48953720910/artifacts/16608545659) | 324 | macos-loopback-only |
| [linux-arm64](https://github.com/levencode-labs/deploom-npm/actions/runs/48953720910/job/150566701459) | [ZIP](https://github.com/levencode-labs/deploom-npm/actions/runs/48953720910/artifacts/16608805063) | 324 | linux-loopback-only |
| [linux-x64](https://github.com/levencode-labs/deploom-npm/actions/runs/48953720910/job/150566701386) | [ZIP](https://github.com/levencode-labs/deploom-npm/actions/runs/48953720910/artifacts/16608216176) | 324 | linux-loopback-only |
| [win32-x64](https://github.com/levencode-labs/deploom-npm/actions/runs/48953720910/job/150566701409) | [ZIP](https://github.com/levencode-labs/deploom-npm/actions/runs/48953720910/artifacts/16608181298) | 324 | proxy-observed |

The [manifest](manifest.json) preserves the original ZIP sizes, digests and expiration dates. Extracted inputs and receipts are committed alongside it. Use the [offline verification command](../README.md#independent-recovery-and-rollback) with the relevant target directory. Windows proxy observation does not establish kernel-level isolation.

## Reader approval

[The lock](../../../../ci/typed-reader-release.json) must equal `ci/mcp-release.json` byte for byte. It authorizes the published MCP 0.2.36 reader at `435cd5be866336cc832aaa37163ba20cf8e58fff`. It leaves the historical reader locks, signing domain, v1–v3 formats and user defaults unchanged. The v4 opt-in is documented in [English](../../../../README.md) and [Russian](../../../../README.ru.md).

Source parity uses a temporary key. The deployment workflow verifies the production signature, lifetime, every record and the three project outcomes of the TypeScript baseUrl recipe on the installed wheel. It repeats those checks after Pages deployment and compares the complete receipt. The scheduled monitor reads the revision from its own verified public data and rejects mismatched or unverified editions. Only successful deployment and readback establish public availability.
