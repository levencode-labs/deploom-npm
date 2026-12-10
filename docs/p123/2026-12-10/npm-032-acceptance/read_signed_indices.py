"""Capture only public signed identities and public EN/RU coverage bytes; no private endpoints."""
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, sys
from deploom_mcp import shared_records_v2, shared_records_v3
base='https://levencode-labs.github.io/deploom-npm/'
out=Path(sys.argv[1]);out.mkdir(exist_ok=True,parents=True)
def fetch(path):
    url=base+path
    with urlopen(url,timeout=30) as r:
        b=r.read(5000001)
        if len(b)>5000000 or r.status!=200 or r.url!=url:
            raise ValueError(path)
        target=out/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(b)
        return path,{'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'date':r.headers.get('date'),'etag':r.headers.get('etag')}
paths=[edition+'/'+file for edition in ('v2','v3') for file in ('index.json','index.sig','freshness.json','freshness.sig')]+['coverage-map.json','COVERAGE.md','COVERAGE.ru.md']
with ThreadPoolExecutor(6) as pool:
    obs={'base':base,'files':dict(pool.map(fetch,paths)),'observedAt':datetime.now(timezone.utc).isoformat(),'verifier':'deploom-mcp 0.2.35 (public installed wheel b5f0d55a716e61e16b9a765f28ee52f32c54cf882abb4cc97e1a42e50c947269)','editions':{}}
for reader in [shared_records_v2,shared_records_v3]:
    edition='v'+str(reader.SCHEMA)
    def raw(name):return (out/edition/name).read_bytes()
    idx=reader.verified_index(raw('index.json'),raw('index.sig'))
    win=reader.verified_freshness(raw('freshness.json'),raw('freshness.sig'),raw('index.json'),idx)
    obs['editions'][edition]={**{k:idx[k] for k in ('revision','sourceSha256','recordCount')},**{k:win[k] for k in ('issuedAt','expiresAt')},'signatureVerified':True}
docs=json.loads((out/'coverage-map.json').read_bytes())['states']['prepared']
for edition,e in obs['editions'].items():
    assert docs[edition+'SourceSha256']==e['sourceSha256']
    assert docs['metrics']['records']==e['recordCount']
assert all(row['revision']==103 and row['recordCount']==1551 for row in obs['editions'].values())
(out/'observed.json').write_text(json.dumps(obs,sort_keys=True,indent=2)+'\n')
print(json.dumps(obs['editions']))
