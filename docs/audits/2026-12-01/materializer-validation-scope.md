# Runtime materializer integration handoff

This directory is an isolated staging copy for PR #189. No runner worktree,
GitHub object, workflow, runtime installation or public corpus was changed to
produce this handoff.

## Files

- `materialize_runtime_cache.py`: standalone helper, to be run by the accepted
  portable candidate Python with `-I -B`; only installed production readers
  and verifiers are used.
- `README.md`: input layout, CLI, acceptance conditions and scope.
- `materialization-rev90.json`: exact successful local assembly receipt for the
  existing published revision 90 / 1,532-record corpus, actual candidate MCP
  0.2.35 / Core 1113e47, original signed Pages bytes and original OSV release
  assets. Its scope is LOCAL_MATERIALIZATION, not live publication acceptance.
- `materializer-validation-rev90.json`: results of the already executed positive
  run and three rejection controls (wrong index pin, invalid index signature,
  corrupted shard). Each rejection produced no success report.
- `cache-inputs-rev90.json`: exact local paths, archive IDs, source hashes and
  freshness/OSV identities. Local paths are handoff locations, not CI constants.

No separate persistent validation test script existed: the negative controls
were executed by the local orchestration recorded in the validation receipt.
No additional test or workflow run was started for this staging copy. Integrate
the helper into the existing actual-runtime CI job and use its current
acceptance gate; do not treat these historical receipts as a new CI result.

## Frozen input choice

For reproducible CI extraction, use `signed-candidate` artifact **15480766978**
from npm workflow **46633001685** (retained to 2027-03-01), ZIP SHA-256
`f5848ceab1b92dd7b5961f1206fba8b4ee28c162d819f62ac4bae7d1acfc03c1`.
Its complete set of 493 v1/v2/v3 files was checked byte-for-byte against the
actually deployed Pages artifact 15479539696. After ordinary ZIP extraction,
the extraction root is the helper's `--pages` input.

Require revision **90**, record count **1532**, and v3 index SHA-256
`24d5f8af19c55fe37bb6c49a4649a344ad96adba9bf78ec4a1d2fc89795b7a4d`.
OSV original release assets belong to
`osv-1796038397-d847d5e30c66e469`; all manifest, archive and database hashes
are retained in `cache-inputs-rev90.json`.

The prepared 1,541-record admission remains held behind PR #187's public-data
failure. Keep the 1,532-record limitation explicit in downstream receipts.
Replace the binding with 1,541 only after its own successful publication,
exact signed freshness/public readback, and new offline materialization.
