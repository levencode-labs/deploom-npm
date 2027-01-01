# Installed root checks for six migration fixtures

This offline replay covers three K1 profiles (npm, pnpm, Yarn Classic) and
the original React/Yarn, TypeScript/pnpm and Vite/Vue/npm cases. Run it in
a checkout with Node 24.18.0, an installed DepLoom MCP wheel, its Python
dependencies and an unexpired publisher-signed mirror under SITE/v4.

```sh
python research/receiver-checks/check.py "$WHEEL" "$SITE" > result.json
```

The check compares installed files with the supplied wheel. Verify its
provenance separately. The mirror uses the installed publisher key.
Project generators write fresh temporary roots. The tool receives one
batch for the exact direct changes in each root, including both halves of
the React and Vite pairs. It must observe each prior version and identify a
pin excluding the target. On the migrated root it must reject or abstain on
the old source and observe the new version on a separate forward probe.
The probe target is synthetic and carries no evidence of availability.
Replaying the original input must recover the same decisions.

The resulting JSON records file hashes, package names, versions, declaration
sections and exact card status. The observed root checks are independent of
recipe coverage. The replay does not install a recipient or run its scripts.
Use the [frozen K1 matrix](../k1/README.md) and [Stage B matrix](../stage-b/README.md)
for actual installation, behavior, expected failures and rollback.
These 14 checks do not contribute to the 75-case holdout.

## Observations on signed revision 139

Both 0.2.54 and the 0.2.55 development wheel returned the 14 root checks.
The following results describe that snapshot only.

| Fixture | Exact cards | Remaining evidence |
| --- | --- | --- |
| React Query, Axios and Playwright on npm | Three UNKNOWN | Check actual call forms and receiver configuration. |
| Same transitions on pnpm and Yarn Classic | None | Each profile requires separate fixture evidence and reviewed conditions. |
| React and React DOM on Yarn Classic | None | Verify paired versions, transition library and explicit nodeRef. |
| TypeScript on pnpm | One UNKNOWN | Inspect project references, baseUrl and retained paths. |
| Vite and Vue plugin on npm | Vite UNKNOWN, plugin absent | Check both target versions, held peer rejection and browser behavior together. |

Fixtures are review inputs. They cannot change signed applicability, the
production corpus or a release on their own.
