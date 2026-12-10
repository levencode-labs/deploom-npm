"""Offline checks of POSIX packages from the independent relocation PR, with no execution."""
from pathlib import Path
import sys,hashlib,base64,tarfile,json,zipfile,io,csv
from concurrent.futures import ThreadPoolExecutor
dir=Path(__file__).resolve().parent
run=48533438800
workflow=json.loads((dir.parent/'checks-npm-db2008ac.json').read_bytes())
assert workflow['sha']=='db2008acb2c798b9937903c68f4a493fb92964ae'
job,=[row for row in workflow['runs'] if row['id']==run]
released=Path(sys.argv[1])
wheel='b5f0d55a716e61e16b9a765f28ee52f32c54cf882abb4cc97e1a42e50c947269'
with released.open('rb') as f:assert hashlib.file_digest(f,"sha256").hexdigest()==wheel
with zipfile.ZipFile(released) as z:
 expected={n:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist() if n.startswith("deploom_mcp/") and not n.endswith("/")}
assert len(expected)==310
scripts=set('cffi-gen-src cvss_calculator deploom-install-skill deploom-mcp deploom-workspace httpx2 idna jsonschema mcp normalizer uvicorn'.split())
def inspect(row):
 p=dir.parent/str(run)/(str(row['id'])+'.zip')
 with p.open("rb") as f:assert 'sha256:'+hashlib.file_digest(f,'sha256').hexdigest()==row['digest']
 with zipfile.ZipFile(p) as z:
  n,=[n for n in z.namelist() if n.endswith('.tgz')]
  data=z.read(n)
 with tarfile.open(fileobj=io.BytesIO(data),mode="r:gz") as outer:
  receipt=json.load(outer.extractfile("package/posix-offline.json"))
  blob=outer.extractfile("package/portable-runtime.tar.gz").read()
  assert hashlib.sha256(blob).hexdigest()==receipt['sha256']
 site="lib/python3.13/site-packages/"
 files={}; owners={}; actual={}
 with tarfile.open(fileobj=io.BytesIO(blob),mode="r|gz") as z:
  for f in z:
   key=f.name.removeprefix('./')
   if key.startswith("bin/") and key[4:] in scripts:
    assert key not in files and f.isfile() and f.mode&0o111
    raw=z.extractfile(f).read()
    assert raw.startswith(b'#!/bin/sh\n') and b'python3.13" -I -B ' in raw and b'stage-' not in raw
    files[key]=raw
   if key.startswith(site+'deploom_mcp/') and not f.isdir():
    assert f.isfile() and key[len(site):] not in actual
    actual[key[len(site):]]=hashlib.file_digest(z.extractfile(f),"sha256").hexdigest()
   if key.startswith(site) and key.endswith(".dist-info/RECORD"):
    for rel,digest,size in csv.reader(io.StringIO(z.extractfile(f).read().decode())):
     if rel.startswith("../../../bin/") and rel[13:] in scripts:
      assert rel[9:] not in owners
      owners[rel[9:]]=(key,digest,size)
 assert set(files)==set(owners)=={'bin/'+n for n in scripts}
 assert len({v[0] for v in owners.values()})==9 and expected==actual
 for n,raw in files.items():
  path,digest,size=owners[n]
  assert digest=="sha256="+base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=") and size==str(len(raw))
 return dict(id=row["id"],name=row['name'],target=receipt["target"],archiveSha256=hashlib.sha256(data).hexdigest(),bytes=len(data),mcpFiles=len(actual),relativeScripts=len(files),verifiedRecords=len(owners),owners=9,scriptSha256={key:hashlib.sha256(raw).hexdigest() for key,raw in sorted(files.items())})
with ThreadPoolExecutor(2) as pool:
 rows=list(pool.map(inspect,job["artifacts"]))
assert len({row['target'] for row in rows})==len(rows)
assert len(rows)==3 and {r["target"] for r in rows}=={"darwin-arm64","linux-x64","linux-arm64"}
local=json.loads((dir/"after.json").read_bytes())
for row in rows:
 assert len(row["scriptSha256"])==11 and all(local.get(k)==v for k,v in row["scriptSha256"].items())
 row["identicalToLocalRelocation"]=True
print(json.dumps(dict(sha=workflow['sha'],run=run,releaseWheelSha256=wheel,scope='PR_PACKAGE_VALIDATION_ONLY',platforms=rows),indent=2,sort_keys=True))
