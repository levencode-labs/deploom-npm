# Public npm 0.2.33 delivery

[Tag publication](https://github.com/levencode-labs/deploom-npm/actions/runs/48951211246) · [Immutable release](https://github.com/levencode-labs/deploom-npm/releases/tag/npm-v0.2.33) · [Main qualification](https://github.com/levencode-labs/deploom-npm/actions/runs/48949251601) · [First public delivery](../2026-12-12/README.md)

The annotated tag object `8e7a3f1d469a04b5fce44641db7ddf4cebb7ae5c` targets [`a63892ac8747f3db3b68399bad0285b9170ec77d`](https://github.com/levencode-labs/deploom-npm/commit/a63892ac8747f3db3b68399bad0285b9170ec77d). [The public readback](npm-033.json) verified both provenance chains, the npm archive, all four release archives, their embedded payloads and the MCP 0.2.36 wheel. The registry tarball and the Windows release archive were byte-identical. The bundled runtime contains Core 0.1.23 and Skill 2.0.34.

| Target | Bytes | Published SHA-256 | Same bytes as main qualification |
| --- | ---: | --- | --- |
| darwin-arm64 | 64594763 | `7fe281566434ad533b5517a0fbf5863f09fd939d2552cec132c67aa6f57df20e` | false |
| linux-arm64 | 98641727 | `ab7939d7501c0ae2f13952e00f5649fd28c5fb5fab79415049a0c14e62a6ccc9` | false |
| linux-x64 | 106418259 | `9b250d811886b027cfb79af79f83aa3582110f349f8914610ec837db62840104` | false |
| win32-x64 | 50846904 | `6db6e35caedb772e17360d42f8f36db41f829830280d75b0230868377e4ff4f8` | true |

[Registry observations](catalog-033.jsonl) distinguish the publish command from registry visibility. [Client checks](registry-clients.json) cover fresh profiles, the protocol, Skill and Windows registry rollback. [The publication inventory](publication.json) links checks and records the original artifact sizes, digests and expirations. Rebuilds can differ from pre-tag archives, so replay uses the exact released bytes.

## Independent recovery and rollback

The reusable registry workflow omits its separate offline evidence job when the caller supplies an expected version. The [native workflow](../../../.github/workflows/p123-published-rollback-wave2.yml) tests published 0.2.32 → 0.2.33 → 0.2.32, including interrupted setup, recovery, changed bytes, invalid active version, mirror-only, private and offline modes. Linux uses a loopback-only network namespace and macOS uses a loopback-only sandbox. The Windows result covers observed proxy requests only. This replay performs no publication and invokes no models.

To verify a retained artifact offline, extract its ZIP into a separate directory, keep `inputs.json` and `lifecycle/receipt.json` together, and run from the repository root with Python 3.11 or newer.

```sh
python -B qualification/p123/fetch_published_wave2.py linux-x64 path/to/extracted --verify
```

Use the target from the artifact name. A successful publication does not by itself approve the optional v4 data channel.
