# Scaling signed migration knowledge

The publisher accepts local public corpus JSON up to 48,000,000 bytes and local review or predicate ledgers up to 16,000,000 bytes. The corpus budget accommodates indented source JSON. The ledger budget covers the roughly 11.9 MB projected for 20,000 reviews at the observed source density. Coverage generation applies these same limits to the corpus and scope ledger and hashes the exact validated inputs.

The publisher validates every record with the pinned MCP record contract, checks unique IDs and content across the corpus, and verifies the reviewed scope, Git fixture bytes and exact version claims. The existing limit is 50,000 records, each up to 8,192 canonical bytes. Scope review retains its bounds of 2,048 sources, four roots per source, 4,096 input blobs per source, 2,000,000 bytes per input and 64,000,000 bytes per source. Pinned fixture proof retains its limits of 16,000 bytes per check and 64,000 bytes per claim receipt. The private monolithic reader still has a 4,000,000-byte budget.

Every signed v2, v3 and v4 edition has the same bounds enforced by existing readers. These limits apply independently to each edition.

| Transport unit | Maximum |
| --- | ---: |
| Index | 2,000,000 bytes |
| Shard | 256,000 bytes |
| Aggregate shard payload | 32,000,000 bytes |
| Shard descriptors | 2,048 |
| Package hash buckets | 256 |

The publisher refuses oversized editions before writing their index or shards. Public signing and deployment consume the validated build, and the readers independently enforce these limits before downloading shards. The partitioner emits the existing canonical JSON, with the same record ordering, content-addressed paths, index format and signature domains.

## Capacity at 20,000 records

20,000 records fit when canonical rows average about 1,599 bytes or less after allowing for the shard envelopes. At the observed 1,776-record cohort density, 20,000 rows project to about 27.1 MB for v2, 32.5 MB for v3 and 33.3 MB for v4, before shard envelopes. That mix exceeds the download budget in v3 and v4. One release must fit every edition it builds. Use the actual serialized shard totals to decide admission.

## Offline measurement

From the npm repository root, use the Python environment with the pinned MCP 0.2.40 wheel, its dependencies and Node 24.18.0. Supply the `src` directory from the historical cache-consumer pin `2306152056667c4a60f2b66aa8d1dfda1ff7b365`.

```powershell
python cache/measure_knowledge_scaling.py --legacy-consumer 'C:\path\to\pinned-mcp\src'
```

A native Windows run used Python 3.14.3 and produced these results for 20,000 synthetic rows. The scoped and typed records used a retained fixture shape and the v4 edition exercised one typed predicate binding. The local source JSON was 34,640,037 bytes and the scope ledger was 9,302,259 bytes.

| Edition | Shard bytes | Shards | Index bytes |
| --- | ---: | ---: | ---: |
| v2 | 26,262,600 | 104 | 20,530 |
| v3 | 31,583,100 | 124 | 24,451 |
| v4 | 31,583,491 | 124 | 24,451 |

The production signing scripts signed the indexes and freshness statements with a temporary test key. The released reader imported every edition from its local mirror and queried all 20,000 records. The historical pin imported and queried v2 and v3. A separate run with the v0.2.33 tagged source imported and queried all 20,000 v2 cards. A 38,280,025-byte publisher input exceeded the shard budget and produced no edition. A separately signed index declaring 32,256,000 shard bytes was refused before reading a shard and the previously installed edition remained in place.

The test exercises retained Git fixture and review checks and replaces the npm registry probe with exact known package and version assertions. HTTP refresh, real registry throughput and hosted publication time remain unmeasured.
