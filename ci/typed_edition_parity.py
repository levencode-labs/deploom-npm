"""Source-only side-by-side parity. Never signs with a production key or enables publishing."""
import argparse
import base64
import hashlib
import json
import os
import platform
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature
from deploom_mcp import shared_records_v2 as v2, shared_records_v3 as v3, shared_records_v4 as v4
from deploom_mcp import shared_knowledge_batch as batch
from evidence_scopes import annotate_corpus, canonical
from knowledge_trust import trusted_commit
from verify_typed_edition import verify
from check_typed_cohort import check_cohort, validate_cohort
from shards_v3 import write_editions
from shards_v4 import build, typed_from_reviewed, validate_typed_corpus
from test_knowledge_editions import verify_legacy_reader


def reject(fn, *args):
    try:
        fn(*args)
    except (InvalidSignature, ValueError):
        return
    raise AssertionError('negative control was not refused')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--legacy-consumer', required=True, type=Path)
    parser.add_argument('--installed-plans', action='store_true')
    args = parser.parse_args()
    if not __debug__ or os.environ.get('DEPLOOM_RECORDS_SIGNING_KEY'):
        raise RuntimeError('Source parity requires assertions and no publisher key')
    if args.installed_plans:
        from installed_release_guard import check_installed
        if not sys.flags.isolated or not sys.dont_write_bytecode:
            raise RuntimeError('Use the isolated installed reader with -I -B')
        identity = check_installed('ci/mcp-release.json')
    root = Path.cwd()
    trusted = trusted_commit(root)
    corpus_file = root / 'knowledge/v2/records.json'
    corpus = corpus_file.read_bytes()
    ledger = Path('knowledge/v3/evidence-scopes.json').read_bytes()
    rules = Path('knowledge/v4/predicates.json').read_bytes()
    scoped = annotate_corpus(corpus, ledger, trusted_commit=trusted)
    typed = typed_from_reviewed(scoped, rules)
    original = json.loads(scoped)['records']
    expected = validate_typed_corpus(typed)['records']
    cohort = validate_cohort(expected)
    revision = max(71, int(subprocess.check_output(['git', 'rev-list', '--first-parent', '--count', trusted])))
    identities = {(r['package'], t[k]) for r in original for t in r['verifiedTransitions'] for k in ('from', 'to')}
    def retained(package, version):
        assert (package, version) in identities
        return True
    for mutation in ('digest', 'unknown', 'unsafe', 'duplicate', 'index'):
        doc = json.loads(rules)
        entry = doc['bindings'][0]
        clause = entry['applicability']['predicates'][0]
        if mutation == 'digest': entry['scopedRecordSha256'] = '0' * 64
        if mutation == 'unknown': entry['id'] = 'no-such-rule'
        if mutation == 'unsafe': clause['code'] = 'untrusted()'
        if mutation == 'duplicate': doc['bindings'].append(entry)
        if mutation == 'index': clause['conditionIndex'] = 999
        reject(typed_from_reviewed, scoped, canonical(doc))
    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    env = dict(os.environ, DEPLOOM_RECORDS_SIGNING_KEY=base64.b64encode(private).decode())
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp) / 'site'
        pin = Path(tmp) / 'test.hex'
        pin.write_text(key.public_key().public_bytes_raw().hex())
        with patch('shards_v2.public_version', side_effect=retained) as check:
            editions = write_editions(corpus, ledger, site, revision=revision, trusted_commit=trusted)
            originals = {p: p.read_bytes() for p in site.rglob('*') if p.is_file()}
            editions['v4'] = build(corpus, ledger, rules, site, revision=revision, trusted_commit=trusted)
            assert all(p.read_bytes() == raw for p, raw in originals.items())
            assert check.call_count == sum(len(r['verifiedTransitions']) for r in original) * 6
        now = int(time.time())
        out = {}
        with patch.object(v2, 'public_key_file', pin), patch('socket.getaddrinfo', side_effect=AssertionError('offline')):
            for reader, rows in ((v2, json.loads(corpus)['records']), (v3, original), (v4, expected)):
                edition = 'v' + str(reader.SCHEMA)
                folder = site / edition
                index, sig = folder / 'index.json', folder / 'index.sig'
                freshness = folder / 'freshness.json'
                def node(*argv, signing=False):
                    subprocess.run(['node', *argv], check=True, timeout=30, env=env if signing else None)
                node('cache/sign-shards-' + edition + '.cjs', index, sig, pin, signing=True)
                node('cache/knowledge-freshness.cjs', 'prepare', index, freshness, str(now))
                node('cache/knowledge-freshness.cjs', 'sign', index, freshness, folder / 'freshness.sig', pin, signing=True)
                def read(path, limit):
                    buf = (folder / path).read_bytes()
                    assert len(buf) <= limit
                    return buf
                assert reader.refresh_from_mirror(Path(tmp) / 'db', read)
                actual = reader.verified_index(index.read_bytes(), sig.read_bytes())
                assert actual == editions[edition]
                decoded = [r for bucket, descriptors in actual['buckets'].items() for d in descriptors
                           for r in reader.verified_shard(read(d['path'], d['bytes']), d, bucket)]
                assert sorted(decoded, key=lambda r: r['id']) == sorted(rows, key=lambda r: r['id'])
                out[edition] = {'records':len(decoded), 'indexSha256':hashlib.sha256(index.read_bytes()).hexdigest(),
                                'sourceSha256': actual['sourceSha256'], 'shards':sum(map(len, actual['buckets'].values()))}
            approval = verify(Path(tmp) / 'approval', typed, revision, site)
            assert approval['records'] == len(original) and approval['typed'] == len(json.loads(rules)['bindings'])
            if args.installed_plans:
                from check_typed_plans import check_plans
                results = check_plans(Path(tmp) / 'approval', approval)
                print(json.dumps(dict(scope='INSTALLED_WHEEL_EPHEMERAL_TEST_KEY',
                                      runtime=identity, plans=results,
                                      transitionContexts=check_cohort(Path(tmp) / 'approval', approval, expected))))
            reject(verify, Path(tmp) / 'other-revision', typed, revision + 1, site)
            reject(v3.verified_index, index.read_bytes(), sig.read_bytes())
            reject(v4.verified_index, (site / 'v3/index.json').read_bytes(), (site / 'v3/index.sig').read_bytes())
            assert not v4.refresh_from_mirror(Path(tmp) / 'corrupt', lambda name, limit:
                bytes(64) if name == 'freshness.sig' else read(name, limit))
            for row in expected:
                if not row.get('applicability'):
                    continue
                t = row['verifiedTransitions'][0]
                hit = v4.lookup(Path(tmp) / 'db', row['package'], t['from'], t['to'], manager=row['packageManagers'][0])
                assert hit['status'] == 'found' and hit['snapshotSchema'] == 4
                assert any(r['id'] == row['id'] and r.get('predicateContract') == row['applicability'] for r in hit['knowledge'])
            q = dict(package='@apollo/client', from_version='3.9.5', to_version='4.2.10', package_manager='npm')
            fresh = batch.lookup_batch(Path(tmp) / 'db', [q])
            assert fresh['snapshotSchema'] == 4 and fresh['results'][0]['status'] == 'found'
            assert any(c['recordId'] == 'apollo4-react-entrypoints' and c['applicability']['status'] == 'UNKNOWN'
                       for c in fresh['results'][0]['knowledge'])
            with patch('time.time', return_value=now + 7 * 86400):
                expired = batch.lookup_batch(Path(tmp) / 'db', [q])
                assert expired['reason'] == 'KNOWLEDGE_FRESHNESS_EXPIRED'
        legacy_env = dict(os.environ, PYTHONPATH=str(args.legacy_consumer.resolve() / 'src'))
        verify_legacy_reader(Path(sys.executable), site, pin, corpus_file, legacy_env,
                             installed=False, signed=True, current_corpus=True)
    print(json.dumps({'scope':'SOURCE_PARITY_EPHEMERAL_TEST_KEY_NOT_PUBLISHED', 'trustedCommit':trusted,
        'revision':revision, 'python':platform.python_version(), 'node':subprocess.check_output(['node','--version'],text=True).strip(),
        'editions':out,'legacyV2':'PASS','typedBindings':len(json.loads(rules)['bindings']),
        'exactBehaviorOrTypecheckTransitions':len(cohort), 'exactTypedQueries':'PASS','lookups':approval['lookups'],'absentRecipient':'UNKNOWN','crossDomain':'REFUSED','alteredFreshness':'REFUSED',
        'expired':'REFUSED','invalidBindingsRefused':5,'registryRequests':0},indent=2))


if __name__ == '__main__':
    main()
