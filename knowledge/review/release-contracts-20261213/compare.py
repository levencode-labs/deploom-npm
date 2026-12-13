"""Validate paired receipts and count verified additional release-edge decisions."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
COHORT = 'de48ca295f8474d3853e2a352e3a448f27183b5dfeb37c9b679abefc7ecf07f3'
ORACLE = 'c2c54ea36031dfbd0d7c6172ca80d0a0c5ca7c4d6077c4809485c7a32cfa3cc8'
SOURCES = ['1bffb260f2bef552eb52125601005b244d1a64d26320f0bc13eda5ed1e037b31',
           '9323fd77a18e204cfdc2bf752c5319f9348c77a0433084270eb488ff134329db',
           'd27f3ad49de1b1542510b82234117fda4cbbaa6fb5e60abfb5b48c69afeab0f4']


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def lines(file, digest):
    raw = file.read_bytes()
    require(sha256(raw).hexdigest() == digest, str(file))
    return list(map(json.loads, raw.splitlines()))


def arm(folder, index):
    receipt = json.loads((folder/'receipt.json').read_bytes())
    require(receipt['cohort'] == COHORT and receipt['identity']['mcpVersion'] == '0.2.38'
            and receipt['edition']['sourceSha256'] == SOURCES[index], 'arm identity')
    require(index != 0 or receipt['publisherVerified'], 'baseline key')
    data = lines(folder/'observed.jsonl', receipt['observationsSha256'])
    return data, receipt


def applicable(x):
    return {card['recordId'] for card in x['cards'] if card['applicability']['status'] == 'APPLICABLE'}


def classify(fact, before, after):
    if fact['proof'] == 'unmatched':
        return 'outside'
    name, old, new = fact['name'], fact['from'], fact['to']
    record = 'release13-' + name.removeprefix('@').replace('/', '-') + '-' + old + '-' + new
    matched = [c for c in after['cards'] if c['recordId'] == record]
    if not matched:
        return 'notDelivered'
    card, = matched
    app = card['applicability']
    if app['status'] != 'APPLICABLE':
        return app['status']
    require(fact['proof'] in ('provider', 'declaration'), 'unconfirmed on receiver')
    mode = {'yarn-berry':'yarn-berry-node-modules', 'yarn-pnp':'yarn-berry-pnp'}.get(fact['profile'],fact['profile'])
    require(after['mode'] == mode and card['package'] == name and
            card['testedTransition'] == {'from':old, 'to':new} and
            card['matchStrength'] == 'verified-exact-transition', 'not exact')
    require(any(q.get('conditionId') == 'locked-source' and q.get('observed') == old
                and q['status'] == 'APPLICABLE' for q in app['confirmedConditions']), 'locked source')
    require(card['authority'] == 'ADVISORY_ONLY' and card['requiresProjectVerification']
            and card['evidenceScope']['level'] == 'source-pinned-metadata'
            and card['evidenceScope']['projectStatus'] == 'UNKNOWN', 'scope')
    dep, value = fact['dep'], fact['range']
    actions = ' '.join(card.get('actions', []))
    if name+'@'+new not in actions or dep+' '+value not in actions or not any(card.get('verification', [])):
        return 'incomplete'
    for prev in before:
        for item in prev['cards'] + [prev['diagnostic']]:
            text = json.dumps(item)
            if dep in text and value in text:
                return 'priorMention'
    if fact['newSatisfies'] is True and fact['oldSatisfies'] is False:
        return 'aligned'
    if fact['newSatisfies'] is True and fact['beforeChild'] == fact['child']:
        return 'retained'
    if fact['newSatisfies'] is True:
        return 'targetProvider'
    return 'declarationOnly'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('arms', nargs=3, type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    cases = lines(HERE/'cohort.jsonl', COHORT)
    oracle = lines(HERE/'oracle.jsonl', ORACLE)
    arms, receipts = zip(*(arm(f,i) for i,f in enumerate(args.arms)))
    require(all(r['identity'] == receipts[0]['identity'] for r in receipts), 'reader drift')
    keys = [(row,name,*pair) for row in cases for name,pair in row['changes'].items()]
    require(len(keys) == 572 and len(cases) == 300, 'denominator')
    counts, profiles = Counter(), {}
    examples, projects, commits, unique = [], set(), set(), set()
    for (row,name,old,new), fact, a,b,c in zip(keys, oracle, *arms, strict=True):
        profile, key = row['profile'], row['id']
        query = dict(package=name, from_version=old, to_version=new, package_manager=profile.split('-')[0])
        require([fact[k] for k in ('id','name','from','to','profile')] == [key,name,old,new,profile], 'oracle/query mismatch')
        require(all(x['id'] == key and x['query'] == query and x['mode'] == a['mode'] for x in (a,b,c)), 'mismatched observation')
        require((applicable(a) | applicable(b)) <= applicable(c), 'lost applicable record')
        loss = a['diagnostic'] and not c['diagnostic']
        if loss:
            counts['suppressedDiagnostics'] += 1
            if a['diagnostic'].get('observedVersion') is not None:
                counts['suppressedWithVersion'] += 1
        status = classify(fact, (a,b), c)
        counts[status] += 1
        prof = profiles.setdefault(profile, Counter())
        prof['total'] += 1
        if status in {'retained','aligned','targetProvider','declarationOnly'}:
            examples.append(dict(**fact,project=row['project'],decision=status))
            prof['confirmed'] += 1
            projects.add(row['project'])
            commits.add(key)
            unique.add((name,old,new))
    report = dict(arms=receipts, cohort=COHORT, oracle=ORACLE, counts=counts, byProfile=profiles,
                  additional=dict(queries=len(examples), recipients=len(projects), commits=len(commits), transitions=len(unique)))
    print(json.dumps({k:v for k,v in report.items() if k not in ('arms','oracle','cohort')}))
    report['observations'] = examples
    args.out.write_bytes((json.dumps(report,sort_keys=True,indent=2)+'\n').encode())


if __name__ == '__main__':
    main()
