# Materialize the candidate's real offline caches

Run `materialize_runtime_cache.py` with the Python inside the accepted portable
candidate archive. The script imports its installed `deploom_mcp`; it does not
install packages, import the source checkout, select a different verifier, or
replace a public key. Candidate wheel and Core provenance must already have been
verified by the caller.

```sh
/path/to/candidate/python -I -B qualification/codex-trials/materialize_runtime_cache.py \
  --pages /path/to/extracted-pages \
  --records /path/to/new-cache/records \
  --osv /path/to/new-cache/osv \
  --osv-input /path/to/downloaded-osv-input \
  --expected-index-sha256 EXACT_V3_INDEX_SHA256 \
  --expected-revision PUBLISHED_REVISION \
  --expected-records PUBLISHED_RECORD_COUNT \
  --expected-osv-tag osv-1796038397-d847d5e30c66e469 \
  --expected-osv-sha256 d847d5e30c66e469b4637f043869ac1eb1e3c81995e2c3795604fed20c75b680 \
  --output /path/to/new-cache/materialization.json
```

Use the exact published v3 index digest and revision from the successful signed
publication/readback receipt. The OSV pins in the example identify the existing
verified edition; replace them if the selected Pages pointer advances. Both OSV
pin options are optional, but the input must always match the supplied Pages
artifact's real `v1/osv.json` tag.

## Inputs and outputs

The extracted Pages root must contain `v1/cache.json`, `v1/cache.sig`,
`v1/osv.json`, and each complete `v2/` and `v3/` edition: `index.json`,
`index.sig`, `freshness.json`, `freshness.sig`, and every referenced shard.
All signatures, freshness statements, shard hashes, scopes, unique record IDs,
and record counts are checked by the installed production readers.

`--osv-input` supports either:

- **Original release assets:** `manifest.json` and the `npm-<sha256>.sqlite.gz`
  asset named by that manifest. Download the two exact URLs from
  `https://github.com/levencode-labs/deploom-npm/releases/download/<tag>/`.
  The original pointer bytes come from `--pages/v1/osv.json`. The production
  `public_cache.refresh` validates pointer → manifest → compressed bytes → SQLite
  through a local-file fetch callback.
- **Retained installed cache:** its original `active.json` and
  `<sha256>.sqlite`, plus the original release `manifest.json` bytes. The latter
  must hash to the Pages pointer and every original field must match the active
  manifest. Production manifest and usable-cache checks reverify freshness,
  manifest fields, size, and the complete uncompressed database hash; the two
  cache files are copied and checked again at the destination. This mode records
  that the original compressed bytes were not used, so its input must already
  be a trusted installed cache. CI should use the original release-assets mode.

The records directory contains the three real production SQLite files plus
`v3-index.json`, `v3-index.sig`, `v3-freshness.json`, and `v3-freshness.sig`, copied
from the committed SQLite edition without reserialization. These bytes provide
the exact binding for the later runner. No synthetic READY metadata is created.

The destination directories and JSON report must not exist. A failed operation
may leave partial new directories, but creates no success report; discard those
partial directories before another invocation. Existing caches are never
overwritten by this script.

## Gate and scope

The final gate calls production `get_installed_state` and requires the actual
installed runtime plus **all four** sources (`osv`, `knowledgeV1`, `knowledgeV2`,
`knowledgeV3`) to be READY. Both modern editions must be FRESH and match the exact
revision, count, and signed lifetime. A production v3 batch must return matches
for all six frozen Codex-task transitions under the exact v3 index digest.
Legacy v1 retains its production `NOT_TIME_BOUNDED` compatibility semantics.

Run preparation before enabling runtime refresh-disabling environment policies;
the helper respects those policies and never unsets them. A Python audit hook
rejects socket operations, and CI should additionally use a network-disabled
namespace after downloading the artifacts. The helper performs no network
requests or automatic retries.

The receipt says `scope: LOCAL_MATERIALIZATION` and
`livePublication: NOT_CHECKED`. It is not a substitute for public publication
readback, native archive acceptance, or a recipient project's checks. Signed
freshness and OSV expiry remain enforced when the resulting image is later used.
