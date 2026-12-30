"""Reader-first v4 admission. Check a signed candidate, then match the deployed bytes."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
import tempfile

from installed_release_guard import check_installed
from knowledge_trust import trusted_commit


def require(condition, message):
    if not condition:
        raise ValueError(message)


def published_revision(receipt, identity, revision_limit, corpus, scoped):
    """Use the deployed edition from this job's verified v1-v3 refresh.

    A later main commit can change unrelated files without deploying Pages.
    This mode is for monitoring only. Deployment still compares exact receipts.
    """
    require(receipt['installedRuntime'] == identity and receipt['aggregateRefresh']['status'] == 'READY',
            'Expected successful readback from the same installed release')
    knowledge = receipt['knowledge']
    revision = knowledge['v1']['revision']
    require(knowledge['reviewedRecordParity'] is True and type(revision) is int
            and 0 < revision <= revision_limit, 'Invalid published knowledge revision or parity')
    for key in ('v1', 'v2', 'v3'):
        row = knowledge[key]
        require(row['signatureVerified'] is True and type(row['revision']) is int
                and row['revision'] == revision, 'Mixed or unverified public editions')
    for key, data in (('v2', corpus), ('v3', scoped)):
        require(knowledge[key]['sourceSha256'] == sha256(data).hexdigest()
                and knowledge[key]['records'] == len(json.loads(data)['records']),
                'Readback belongs to a different reviewed corpus')
    return revision


def check_bindings(root, rows, reader):
    positive = negative = 0
    receiving = [r for r in rows if r['id'].startswith('receiving-20261210-')]
    require(len(receiving) == 10 and all('applicability' in r for r in receiving),
            'Incomplete typed receiving-project bindings')
    for row in rows:
        if 'applicability' not in row:
            continue
        transition = row['verifiedTransitions'][0]
        for manager in ('npm', 'pnpm', 'yarn'):
            result = reader.lookup(root, row['package'], transition['from'], transition['to'], manager=manager)
            require(result is not None and result['ok'] and result['snapshotSchema'] == 4
                    and result['snapshotSource'] == 'verified-pages'
                    and result['authority'] == 'ADVISORY_ONLY' and not result['recipes'],
                    'Unverified typed query')
            matches = [card for card in result['knowledge'] if card['id'] == row['id']]
            if manager not in row['packageManagers']:
                require(not matches, 'Unreviewed manager received typed card')
                negative += 1
                continue
            require(len(matches) == 1 and result['status'] == 'found', 'Missing exact typed card')
            card = matches[0]
            require(card['predicateContract'] == row['applicability']
                    and card['matchStrength'] == 'verified-exact-transition'
                    and card['requiresProjectVerification'] is True
                    and card['evidenceScope'] == row['evidenceScope'], 'Typed card context differs')
            positive += 1
    return {'exact': positive, 'unsupportedManagers': negative, 'receiving': len(receiving)}


def refresh_published(root, refresh, diagnostics):
    """Emit bounded diagnostics in Actions logs, outside the byte-equality receipt."""
    with diagnostics.capture() as report:
        accepted = refresh(root)
    if accepted is not True:
        detail = {'stage': 'published-v4-refresh', 'observations': diagnostics.projection(report)}
        raise ValueError('Published v4 refresh failed ' + json.dumps(detail, sort_keys=True))


def verify(root, expected, revision, site=None):
    from deploom_mcp import shared_records_v2 as v2, shared_records_v4 as v4
    from deploom_mcp import cache_status, knowledge_freshness
    if site is not None:
        folder = (site / 'v4').resolve()
        def read(name, limit):
            path = folder / name
            require(path.resolve().is_relative_to(folder) and not path.is_symlink(), 'Invalid candidate path')
            with path.open('rb') as stream:
                data = stream.read(limit + 1)
            require(len(data) <= limit, 'Candidate over budget')
            return data
        require(v4.refresh_from_mirror(root, read), 'Signed v4 candidate rejected')
    else:
        from deploom_mcp import source_diagnostics
        refresh_published(root, v4.refresh, source_diagnostics)
    status = cache_status.knowledge_status(root, typed=True)
    require((status['status'], status['freshness'], status['completeness'], status['revision']) ==
            ('READY', 'FRESH', 'COMPLETE', revision), 'Wrong v4 lifetime, completeness or revision')
    path = root / v4.DB
    with v2.stable_read(path), closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        index, (raw, signature, _) = v2.read_index(db, domain=v4.DOMAIN, schema=4)
        require(index['revision'] == revision and index['sourceSha256'] == sha256(expected).hexdigest(),
                'Signed v4 source differs from the admitted reviewed corpus')
        window = v4.read_freshness(db, index, raw)
        rows = [record for bucket, group in index['buckets'].items() for desc in group
                for record in v4.read_shard(db, desc, bucket, window)]
        ordered = lambda items: sorted(items, key=lambda record: record['id'])
        require(ordered(rows) == ordered(json.loads(expected)['records']), 'Signed record or evidence mismatch')
        statement, statement_sig = knowledge_freshness.stored_pair(db)
        require(v4.read_freshness(db, index, raw)['freshness'] == 'FRESH', 'Expired during readback')
    lookups = check_bindings(root, rows, v4)
    return {'lookups': lookups, 'revision': revision, 'schema': 4, 'records': len(rows),
            'typed': sum('applicability' in r for r in rows),
            'sourceSha256': index['sourceSha256'], 'indexSha256': sha256(raw).hexdigest(),
            'indexSignatureSha256': sha256(signature).hexdigest(), 'freshnessSha256': sha256(statement).hexdigest(),
            'freshnessSignatureSha256': sha256(statement_sig).hexdigest(), 'window': window}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--site', type=Path)
    source.add_argument('--approved', type=Path)
    source.add_argument('--published-with', type=Path, help='Monitor v4 against the same-job v1-v3 readback')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    lock = Path('ci/mcp-release.json')
    require(Path('ci/typed-reader-release.json').read_bytes() == lock.read_bytes(),
            'Explicit v4 approval must bind the exact current published wheel lock')
    identity = check_installed(lock)
    sys.path.insert(0, str(Path('cache').resolve()))
    from shards_v4 import typed_from_reviewed
    from evidence_scopes import annotate_corpus
    import subprocess
    trusted = trusted_commit(Path.cwd())
    require(trusted == subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip(), 'Stale publisher checkout')
    revision = int(subprocess.check_output(['git','rev-list','--first-parent','--count',trusted]))
    corpus = Path('knowledge/v2/records.json').read_bytes()
    scoped = annotate_corpus(corpus,
                             Path('knowledge/v3/evidence-scopes.json').read_bytes(), trusted_commit=trusted)
    if args.published_with:
        revision = published_revision(json.loads(args.published_with.read_bytes()), identity, revision, corpus, scoped)
    expected = typed_from_reviewed(scoped, Path('knowledge/v4/predicates.json').read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        receipt = dict(runtime=identity, commit=trusted, edition=verify(Path(tmp), expected, revision, args.site))
        from check_typed_plans import check_plans
        receipt['planAcceptance'] = check_plans(Path(tmp), receipt['edition'])
    if args.approved:
        require(json.loads(args.approved.read_bytes()) == receipt, 'Published v4 differs from approved signed bytes')
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
