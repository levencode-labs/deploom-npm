"""Compare the PR and main native archives, excluding tar headers only at the file level."""
from pathlib import Path
import json,hashlib,tarfile,zipfile,io,sys
from concurrent.futures import ThreadPoolExecutor
d=Path(__file__).resolve().parent
def sha(data):return hashlib.sha256(data).hexdigest()
def collect(tar):
 files={}
 for member in tar:
  name=member.name.removeprefix('./')
  if member.isdir():continue
  assert name not in files
  digest=hashlib.file_digest(tar.extractfile(member),'sha256').hexdigest() if member.isfile() else 'link:'+member.linkname
  files[name]=[digest,member.mode]
 return files
def inventory(run,id):
 with zipfile.ZipFile(d/run/(str(id)+'.zip')) as z:
  name,=[n for n in z.namelist() if n.endswith('.tgz')]
  data=z.read(name)
 with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as tar:
  outer=collect(tar)
  raw=tar.extractfile('package/portable-runtime.tar.gz').read()
 with tarfile.open(fileobj=io.BytesIO(raw),mode='r|gz') as tar:inner=collect(tar)
 return sha(data),outer,inner
def check(args):
 host,a,b=args
 first=inventory('48528227549',a)
 second=inventory('48530061832',b)
 def delta(i):
  old,new=first[i],second[i]
  diff=sorted(k for k in old.keys()|new.keys() if old.get(k)!=new.get(k))
  return {'prFiles':len(old),'mainFiles':len(new),'different':len(diff),'examples':diff[:18],'mcpDifferences':sum('/deploom_mcp/' in k for k in diff)}
 return host,dict(pr=first[0],main=second[0],outer=delta(1),portable=delta(2))
with ThreadPoolExecutor(max_workers=2) as pool:
 result=dict(pool.map(check,[('darwin-arm64',16398421897,16398825896),('linux-x64',16395018656,16396029643),('linux-arm64',16395903080,16398975091)]))
print(json.dumps(result,sort_keys=True,indent=2))
