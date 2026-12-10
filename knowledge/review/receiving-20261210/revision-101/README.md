# Public knowledge receipt: production revision 101

This branch retains a point-in-time observation. It does not update Pages,
the runtime distribution or a trust root.

- [Frozen project and environment plan](https://github.com/levencode-labs/deploom-npm/tree/48a293af51be65d0414cda05da8b6876c866d438/fixtures/receiving-project-wave-20261210)
- [Fixtures, including original failures and retries](https://github.com/levencode-labs/deploom-npm/tree/0e9f1dc20704ad520e1ea2e7c1197927a68d57cc/fixtures/receiving-project-wave-20261210)
- [Native and manager qualification](https://github.com/levencode-labs/deploom-npm/actions/runs/48510568621) and [persisted raw receipts](https://github.com/levencode-labs/deploom-npm/tree/b9ac7e31a43020f80e0181b224e05a2685d68e9b/knowledge/review/receiving-20261210/qualification)
- [Installed reader checks](https://github.com/levencode-labs/deploom-npm/actions/runs/48512994173)
- [Production signing, deployment and full installed readback](https://github.com/levencode-labs/deploom-npm/actions/runs/48514772161) at b9ac7e31a43020f80e0181b224e05a2685d68e9b.

See observed.json for dates, artifact IDs, SHA-256 digests, exact retention
windows and versions. manifest.json indexes these files; the inner manifest
in evidence.zip covers every other archive member. The ZIP preserves both
public versions of the coverage map and EN/RU documentation, public index
and freshness bytes before and after the deployment, the full production
v2 and v3 signed data, and the original downloaded reader-acceptance and
readback ZIPs. The signed-candidate container also included unrelated
historical site documents. Its reported digest and size were checked before
copying only the listed data and documentation members into signed-editions.zip.
The contained bytes are unchanged. Copies retained in this Git branch
are independent of the Actions artifact expiry dates.

The previous deployment was revision 99 (1,541 records); the new deployment
is revision 101 (1,551 records). The release reader 0.2.34 and the separate
data gate 0.2.35 both read the whole published corpus. The older installed
0.2.33 accepted the same signed v2 candidate before deployment. The data gate
is not a release of the runtime. A tested pnpm workload does not change
Core's authoritative support, and Yarn PnP was tested for refusal only.
Results apply to the archived projects, versions, managers, systems and
browsers. See cohort.json and plan/ inside the ZIP.

## Offline verification

Use a separately trusted checkout of
[deploom-mcp at 3cca15d1](https://github.com/levencode-labs/deploom-mcp/tree/3cca15d1aa968464182fdd6efa172796eb92e873)
and Python with its dependencies installed. From this directory:

    PYTHONPATH=/path/to/deploom-mcp/src python3 verify.py evidence.zip 163f1826bd0c9ec5483fe6129a60620b4669d209a5066520a63bb497ecf2d93f

The verifier checks the archive manifest, observed artifact identities,
both production signature domains, signed lifetimes and their exact binding
to the public indices, every shard, both projections, deployed documentation,
and the retained installation reports. It validates historical identities;
this is not proof that the signed lifetime is still current. GitHub API
observations and documentation are not themselves signed knowledge.
