"""Offline replay of every preselected recurring direct upgrade on a freshly installed MCP."""
import argparse
import asyncio
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from unittest.mock import patch
from contextlib import nullcontext

HERE = Path(__file__).resolve().parent
SET_HASH = "de48ca295f8474d3853e2a352e3a448f27183b5dfeb37c9b679abefc7ecf07f3"
def check(value, reason):
    if not value:
        raise ValueError(reason)

def load():
    data=(HERE/'cohort.jsonl').read_bytes()
    check(sha256(data).hexdigest()==SET_HASH, 'cohort changed')
    return [json.loads(s) for s in data.splitlines()]

def restore(args):
    import extract_training as src
    all_extra={}
    for row in load():
        repo=src.Source(args.repos,row['project'])
        try:
            check(src.git(repo.path,'rev-parse',row['head']+'^1').decode().strip()==row['base'],'wrong parent')
            for side in ('base','head'):
                dest=args.inputs/row['id']/side
                dest.mkdir(parents=True,exist_ok=True)
                for name,key in [('package.json','Manifest'),(row['lock'],'Lock'),('.yarnrc.yml','YarnConfig'),('pnpm-workspace.yaml',None)]:
                    raw=repo.read(row[side],name)
                    if key=='YarnConfig' and not row['profile'].startswith('yarn-'):
                        raw=None
                    if key:
                        check(src.digest(raw)==row['sha256'][side+key], 'wrong source bytes')
                    if raw:
                        (dest/name).write_bytes(raw)
                        if key is None:
                            all_extra[row['id']+'/'+side+'/'+name]=src.digest(raw)
        finally:
            repo.close()
    data=(json.dumps(all_extra,sort_keys=True,indent=2)+'\n').encode()
    (args.inputs/'additional.json').write_bytes(data)
    print('Rehydrated',len(load()),sha256(data).hexdigest())

async def query(args):
    from installed_release_guard import check_installed
    from evaluate_receivers import verify
    identity=check_installed(str(args.npm/'ci/mcp-release.json'))
    check(identity['mcpVersion']=='0.2.38','use the pinned 0.2.38 release')
    from deploom_mcp import server,shared_records_v2 as v2
    extra=json.loads((args.inputs/'additional.json').read_bytes())
    if (HERE/'additional.json').exists():
        check(json.loads((HERE/'additional.json').read_bytes())==extra,'workspace bytes changed')
    arm=args.out
    arm.mkdir(exist_ok=False)
    trust=nullcontext()
    if args.test_key:
        check(args.test_key.resolve()==(args.site/'test-public.hex').resolve() and
              args.test_key.read_text().strip()!=v2.public_key_file.read_text().strip(),'bad test pin')
        trust=patch.object(v2,'public_key_file',args.test_key.resolve())
    count=Counter()
    with tempfile.TemporaryDirectory() as temp,trust:
        root=Path(temp).resolve()
        os.environ.update(DEPLOOM_MCP_RECORDS_DIR=str(root),DEPLOOM_MCP_KNOWLEDGE_V4='1',DEPLOOM_MCP_RECORDS_MIRROR_ONLY='1')
        edition,_=verify(root,args.site/'v4')
        check(edition['sourceSha256']==args.sha256,'source drift')
        os.environ['DEPLOOM_MCP_LOCAL_CACHE_ONLY']='1'
        with (arm/'observed.jsonl').open('w',encoding='utf8',newline='\n') as output:
            for row in load():
                folder=args.inputs/row['id']/'base'
                files={p.name:sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
                expect={'package.json':row['sha256']['baseManifest'],row['lock']:row['sha256']['baseLock']}
                if row['sha256']['baseYarnConfig']:
                    expect['.yarnrc.yml']=row['sha256']['baseYarnConfig']
                if (key:=row['id']+'/base/pnpm-workspace.yaml') in extra:
                    expect['pnpm-workspace.yaml']=extra[key]
                check(files==expect,'unexpected receiver inputs')
                for package,(old,new) in row['changes'].items():
                    q=dict(package=package,from_version=old,to_version=new,package_manager=row['profile'].split('-')[0])
                    response=await server.get_shared_migration_knowledge_batch_tool(transitions=[q],project_path=str(folder.resolve()))
                    body=response.structured_content
                    check(not response.is_error and body.get('ok') and body['snapshotSha256']==edition['indexSha256'] and
                          body['snapshotSchema']==4 and body['freshness']=='FRESH' and body['authority']=='ADVISORY_ONLY'
                          and body['sourceSha256']==args.sha256,'unverified response')
                    item,=body['results']
                    check(all(item.get(k)==v for k,v in q.items()),'identity changed')
                    cards=[c for c in item['knowledge'] if c['matchStrength']=='verified-exact-transition']
                    raw=json.dumps(body,sort_keys=True,separators=(',',':')).encode()
                    out=dict(id=row['id'],query=q,sha256=sha256(raw).hexdigest(),mode=body.get('projectObservation',{}).get('managerMode'),
                             diagnostic=item.get('diagnostic'),cards=cards)
                    output.write(json.dumps(out,sort_keys=True,separators=(',',':'))+'\n')
                    count['queries']+=1
                    count['exact']+=int(bool(cards))
                    count['applicable']+=int(any(c['applicability']['status']=='APPLICABLE' for c in cards))
                    if count['queries']%100==0:
                        print(count,flush=True)
                check(files=={p.name:sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()},'mutated inputs')
        report=dict(edition=edition,publisherVerified=not args.test_key,identity=identity,counts=count,cohort=SET_HASH,
                    observationsSha256=sha256((arm/'observed.jsonl').read_bytes()).hexdigest())
        (arm/'receipt.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
        print(count)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('task',choices=['restore','query'])
    for option in ('npm','repos','inputs','site','test-key','out'):
        p.add_argument('--'+option,type=Path,required=option in ('npm','inputs'))
    p.add_argument('--sha256')
    args=p.parse_args()
    sys.path[:0]=[str(args.npm/'ci'),str(args.npm/'knowledge/review/receiving-20261213')]
    if args.task=='restore':
        restore(args)
    else:
        asyncio.run(query(args))
