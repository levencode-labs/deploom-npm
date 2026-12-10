import io,json,hashlib,sys,zipfile,tarfile,shutil,os
from pathlib import Path
src=Path(__file__).resolve().parent
npm=Path(sys.argv[1]).resolve()
run=sys.argv[2]
sha=sys.argv[3]
base=src/run
sys.path.insert(0,str(npm/'qualification/postmerge-cli'))
import stage
mode='NONPUBLISHING_QUALIFICATION'
checks=json.loads((src/f'checks-npm-{sha[:8]}.json').read_text())
run_data,=[row for row in checks['runs'] if str(row['id'])==run]
assert checks['sha']==sha and run_data["state"]=="success"
summary=json.loads((base/"unified-candidate-acceptance/unified-candidate.json").read_text())
payloads=json.loads((base/"unified-candidate-acceptance/native-payloads.json").read_text())
assert summary["status"]==payloads['status']=='PASS'
assert summary["npmCommit"]==sha and summary["runtimeReleaseAccepted"] is False and summary["scope"]==mode
assert len(summary["archives"])==4 and summary["runtime"]==stage.wheel_identity(True)
assert payloads['mcpWheelSha256']==stage.RELEASE_WHEEL_SHA
assert payloads["npmVersion"]==summary["npmVersion"]=="0.2.32"
assert set(payloads['archives'])=={'linux-x64','linux-arm64','win32-x64','darwin-arm64'}
results=[]
expected={'previous':['0.2.34','8c65fc7311062169d1b1e058c5463a39efaed3d9'],'updated':['0.2.35',stage.CORE_HEAD]}
expected.update(recovery=expected['previous'],rollback=expected['previous'])
for item in summary['archives']:
 target=item["target"]
 name='cli-postmerge-'+target
 meta,=[entry for entry in run_data["artifacts"] if entry["name"]==name]
 assert meta["workflow_run"]["head_sha"]==sha
 raw=base/(str(meta['id'])+".zip")
 assert "sha256:"+stage.charge(raw)==meta["digest"] and raw.stat().st_size==meta["size_in_bytes"]
 with zipfile.ZipFile(raw) as zipf:
  receipt,=[p for p in zipf.namelist() if p.endswith('/receipt.json')]
  assert hashlib.sha256(zipf.read(receipt)).hexdigest()==item["receiptSha256"]
  data=json.loads(zipf.read(receipt))
  assert data['status']=='PASS' and data['lifecycle']==expected and data["proxyObservedRequests"]==[]
  assert data["candidateRuntime"]["installedArchiveFilesVerified"]==315
  assert data["candidateRuntime"]["wheelSha256"]==stage.RELEASE_WHEEL_SHA
  assert all(data["corruption"].values())
  private=data["installedKnowledgeModes"]["private"]
  assert {k:v['status'] for k,v in private.items()}=={"signed":"found","wrongDigest":"private-snapshot-unavailable","withoutOptIn":"skipped-private-scope"}
  archive,=[p for p in zipf.namelist() if p.endswith('.tgz')]
  assert zipf.getinfo(archive).file_size==item["bytes"] and Path(archive).name==item['name']
  with zipf.open(archive) as f:
   digest=hashlib.file_digest(f,"sha256").hexdigest()
  assert digest==item['sha256']==payloads['archives'][target]['sha256']
  assert payloads['archives'][target]['files']==310
  if target!="win32-x64":
   lines=(base/name/'installed.log').read_text().splitlines()
   clients=[json.loads(l) for l in lines if l.startswith('{"client"')]
   assert sorted(r["client"] for r in clients)==["claude","codex","opencode"]
   assert all(r["tools"]==17 and r["skill"]=='2.0.33' for r in clients)
  results.append(dict(target=target,artifact=meta["id"],egress=data['egressBoundary'],sha256=digest,bytes=item["bytes"],receiptSha256=item['receiptSha256'],installedFiles=315,mcpModulesAndResources=310))
assert len({i['target'] for i in results})==4
print(json.dumps(dict(status='PASS',scope=mode,source=sha,run=run,platforms=results),indent=2))
