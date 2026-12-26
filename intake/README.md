# Public package review queue

This standalone experiment produces T0 review material. No input from a project or a user's migration history is accepted. It has no client API, publishing action, signature, installation, or database write. It lives outside the cache publisher's push paths. The draft [workflow](workflow.yml.example) is inactive.

## Boundary

The collector has seven fixed public names and one HTTPS origin. It chooses the stable numeric version at latest and the highest stable version one major below it, regardless of release dates. This narrow comparison misses changes between minor releases and can miss several changes between runs. Neither timestamps nor a cache cursor are used to claim complete history. A changed owner, tag, repository or license requires independent review. An SRI from the same origin as the bytes cannot establish independent provenance.

The collector writes to a new directory only. Budget per run is at most 21 GET requests before retries (there are none), 32 MB per packument, 16 MB per compressed archive, 448 MB total payload upper bound. Partial failures are recorded in index.json. The validator reads the supplied files locally. It checks a 24-hour transport-age limit, package identities, target selection, archive SRI, compressed and decoded bounds, and agreement between registry fields and package/package.json. It reads tar entries in memory, never extracts paths or imports code. Agent instructions, README text, scripts, links, and arbitrary failure strings have no route to a command. Treat all identifiers in output as untrusted data.

## Running

Use Python 3.12+ with semantic-version 2.10.0 from the existing hashed lock in ci/typed-cache-requirements.txt. Run from the repository root in an isolated directory. The first command is offline.

```sh
python -IB -m unittest discover -s intake -v
```

Only the fetch command needs public registry access. Run it in an empty environment without credentials or access to private hosts. Never hand a raw artifact to a general-purpose agent. The validator needs no network. The example uses separate runners and clears the subprocess environment. Runner egress policy and resource isolation must be verified before enabling it. An empty environment alone cannot enforce network isolation.

```sh
python -IB intake/fetch_candidates.py raw
python -IB intake/candidate_queue.py raw > report.json
```

A successful command means that a report was formed. Inspect quarantine, missingPriorFacts and each pair's behavior flag even at zero drafts. Unsupported ranges, metadata errors, an incomplete source or contradictory binding give no usable fact. Unknown equivalence is quarantined per field. For optional peers, apply the check only when the provider is present. A missing provider is different from unknown presence.

## Human review

- Review at most five facts per week, one per package before a second from the same package. A time estimate includes 30 minutes per run and 10–20 minutes per selected fact. The estimate excludes behavior tests and incident handling.
- Each exact npm pair has a subject key. The candidate ID also binds source hashes, release timestamps, claim, evidence mode, witness and extractor version. Semver components are limited to nine decimal digits. Equivalent normalized ranges are skipped. A stable witness demonstrates a difference between the two parsed ranges, without implying a published version, broken code or a required upgrade.
- Recheck origin and compare against reviewed records and Core. Confirm a positive and negative example. For a behavioral claim require a separate reviewed fixture. A reviewer can carry proposedLedger into a **separate trusted file** and set decision to PENDING, HOLD, REJECT or KEEP_FOR_TESTS for the exact ID. Pass that file via `--ledger`. Never take it from an untrusted artifact as an approval. No decision here can approve publication.
- With unchanged input the canonical bytes repeat. Carrying the ledger suppresses duplicate drafts. Pending items remain visible until a human decides. If the pair changes, missingPriorFacts lists older keys to revisit in their retained reports. Same name and version with different bound content or a conflicting claim blocks that pair. Resolve manually and retain the prior evidence. The checked-in ledger is empty. The example workflow does not persist review decisions across runs.
- Keep this experiment separate from all OSV, cache and release jobs. Stop it by leaving the example inactive. No workflow consumes this queue. Never grant this collector contents write, pull request access, an identity token, signing material or a deployment environment.
