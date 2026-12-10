import json,hashlib,zipfile
from pathlib import Path
root=Path(__file__).resolve().parent
def identity(row):
 t=row["transport"][-1]
 return dict(code=row['httpCode'],bytes=row['bytes'],body=row['bodySha256'],request=row['requestEtagSha256Prefix'],reply=row['returnedEtagSha256Prefix'],sourceUrl=row['requestUrlSha256'],route=row['route'],server=t.get('headerFingerprints',{}).get('x-served-by',{}).get('sha256'))
rows=[]
for f in sorted(root.glob('*/windows-public-cache-diagnostics/live-cache-receipt.json'))+sorted(root.glob('*/attempt-1/live-cache-receipt.json')):
 a=json.loads(f.read_bytes())
 if a['identity']['workflowRunId']=='48530061849' and a['identity']['workflowAttempt']=='1' and f.parent.name!='attempt-1':continue
 for q in a['profiles']:
  rows.append(dict(identity=a['identity'],status=q["status"],started=q['startedAt'],profile=q['profile'],coldIndex=[identity(r) for r in q['cold'] if r['route']=='records-index'],warm=[identity(r) for r in q["warm"]],comparisons=q.get("comparisons")))
rows.sort(key=lambda row: row['started'])
failed=next(r for r in rows if r['identity']['workflowRunId']=='48530061849' and r['identity']['workflowAttempt']=='1')
assert failed['status']=='failed'
assert failed['coldIndex'][0]['reply']==failed['warm'][1]['request']!=failed['warm'][1]['reply']
with zipfile.ZipFile(root/'48530061843/16399440875.zip') as z:
 for path,r in zip(['v1/cache.json','v1/cache.sig'],failed['warm'][1:]):
  assert hashlib.sha256(z.read(path)).hexdigest()==r['body']
  assert hashlib.sha256(('https://levencode-labs.github.io/deploom-npm/'+path).encode()).hexdigest()==r['sourceUrl']
for r in rows:
 assert len(r['coldIndex'])==1
 print(r["started"],r['profile'],r['status'],r['coldIndex'][0]['reply'],r['coldIndex'][0]['body'][:8],[(w["code"],w["bytes"],w['reply']) for w in r["warm"]])
(root/'warm-observations.json').write_text(json.dumps(rows,sort_keys=True,indent=2)+'\n')