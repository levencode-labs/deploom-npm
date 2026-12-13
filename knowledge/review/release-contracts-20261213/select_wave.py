"""Freeze the additional project-disjoint recurrence cohort from available first-parent objects."""
import argparse
import collections
import json
from pathlib import Path
import re
import sys

def main():
    ap=argparse.ArgumentParser()
    for name in ['review','repos','heads','out']:
        ap.add_argument('--'+name,type=Path,required=True)
    args=ap.parse_args()
    sys.path.insert(0,str(args.review.resolve()))
    import extract_training as src
    def rows(which):
        return [json.loads(line) for line in (args.review/(which+'.jsonl')).read_bytes().splitlines()]
    train=rows('training')
    excluded=train+rows('holdout')
    projects={x['project'].lower() for x in excluded}
    seen={x['head'] for x in excluded}
    transitions={(p,*x['changes'][p]) for x in train for p in x['directions']}
    listed=Path(__file__).with_name('projects.txt').read_text().splitlines()
    heads=dict(line.split() for line in args.heads.read_text().splitlines())
    if set(heads)!=set(listed) or projects.intersection(p.lower() for p in listed):
        raise ValueError('incomplete list or overlapping projects')
    out=[]
    counts=collections.Counter()
    for project in listed:
        head=heads[project]
        if head=='unavailable':
            counts['unavailable']+=1
            continue
        if not re.fullmatch('[0-9a-f]{40}',head):
            raise ValueError('invalid head')
        repo=src.Source(args.repos,project)
        try:
            lock=next((k for k in src.LOCKS if repo.read(head,k)),None)
            if not lock:
                counts['noRootLock']+=1
                continue
            history=src.git(repo.path,'log','--first-parent','-n','52','--format=%H %P',head,'--',lock).decode().splitlines()
            compared=False
            previous={}
            for line in history:
                ids=line.split()
                if len(ids)<2 or ids[0] in seen:
                    continue
                h,b=ids[:2]
                try:
                    before=repo.snapshot(b,lock)
                    after=previous.get(h) or repo.snapshot(h,lock)
                    previous={b:before}
                    if not before or not after or before['rawLock']==after['rawLock'] or 'berry-default' in [before['mode'],after['mode']]:
                        continue
                    row=repo.extract(before,after,lock,'package.json')
                except (ValueError,TypeError,KeyError,AttributeError,src.yaml.YAMLError):
                    counts['unreadablePairs']+=1
                    continue
                if not row:
                    continue
                compared=True
                seen.add(h)
                counts['classifiedCommits']+=1
                counts['classifiedUpgrades']+=len(row['directions'])
                names=sorted(n for n in row['directions'] if (n,*row['changes'][n]) in transitions)
                if not names:
                    continue
                out.append(dict(id='new-'+h[:16],project=project,base=b,head=h,lock=lock,profile=row['profile'],
                                manifest=row['manifest'],sha256=row['sha256'],changes={n:row['changes'][n] for n in names}))
            counts['projectsWithUpgrades']+=int(compared)
        finally:
            repo.close()
    counts.update(dict(listed=len(listed),repeatedProjects=len({r['project'] for r in out}),repeatedCommits=len(out),
                       repeatedEdges=sum(len(r['changes']) for r in out)))
    args.out.mkdir(parents=True,exist_ok=False)
    data=b''.join((json.dumps(r,sort_keys=True,separators=(',',':'))+'\n').encode() for r in out)
    (args.out/'cohort.jsonl').write_bytes(data)
    (args.out/'counts.json').write_text(json.dumps(dict(counts,cohortSha256=src.digest(data)),sort_keys=True,indent=2)+'\n')
    print(counts,src.digest(data))

if __name__=='__main__':
    main()
