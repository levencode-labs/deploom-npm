"""Explicit input acquisition; never used by replay to change a failed frozen case."""
from __future__ import annotations
import argparse, concurrent.futures, hashlib, io, json, os, pathlib, shutil, subprocess, tarfile, time
HERE = pathlib.Path(__file__).resolve().parent
COHORT = json.loads((HERE / 'cohort-v1.json').read_text())

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def manager(name):
    if name == 'npm': return ['npm']
    package = HERE / 'tools' / 'node_modules' / name
    data = json.loads((package / 'package.json').read_text())
    binary = data['bin']
    if isinstance(binary, dict): binary = binary.get('pnpm') or binary.get('yarn') or next(iter(binary.values()))
    return ['node', str(package / binary)]
def archive(source, destination, expected):
    found = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    if found != expected: raise ValueError(f'SOURCE_IDENTITY_MISMATCH: {found} != {expected}')
    data = subprocess.check_output(['git', '-C', str(source), 'archive', 'HEAD'])
    destination.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar: tar.extractall(destination, filter='data')
def run(command, cwd, out):
    start = time.monotonic()
    try:
        p = subprocess.run(command, cwd=cwd, env={**os.environ, 'CI':'true', 'PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD':'1'}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        code, data = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e: code, data = 124, (e.stdout or b'') + b'\nACQUISITION_TIMEOUT\n'
    out.write_bytes(data)
    return {'command':command,'exitCode':code,'seconds':round(time.monotonic()-start,3),'log':str(out.relative_to(HERE)), 'logSha256':sha(out), 'logBytes':out.stat().st_size}
def save_inputs(source, destination, names):
    destination.mkdir(parents=True,exist_ok=True)
    entries=[]
    for name in names:
        p=source/name
        if p.is_file():
            target=destination/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
            entries.append({'path':str(target.relative_to(HERE)),'sourcePath':name,'sha256':sha(target),'bytes':target.stat().st_size})
    return entries

def acquire_project(name, sources, scratch):
    project=COHORT['projects'][name]; relevant=[c for c in COHORT['cases'] if c['project']==name]
    baseline=scratch/name/'baseline'; archive(sources/name,baseline,project['commit'])
    out=HERE/'acquisition'/name;out.mkdir(parents=True,exist_ok=True)
    results={'project':name,'commit':project['commit'],'baseline':{'source':'upstream' if project['upstreamLock'] else 'audit-generated'},'targets':{}}
    if not project['upstreamLock']:
        manifest=json.loads((baseline/'package.json').read_text())
        for case in relevant:
            for package,versions in case['changes'].items(): manifest['devDependencies'][package]=versions[0]
        (baseline/'package.json').write_text(json.dumps(manifest,indent=2)+'\n')
        step=run(['npm','install','--package-lock-only','--ignore-scripts','--no-audit','--no-fund','--strict-peer-deps'],baseline,out/'baseline.log');results['baseline']['acquisition']=step
        if step['exitCode']:
            results['baseline']['status']='BLOCKED'; (out/'result.json').write_text(json.dumps(results,indent=2)+'\n');return results
    results['baseline']['inputs']=save_inputs(baseline,HERE/'inputs'/name/'baseline',['package.json',project['lock'],'pnpm-workspace.yaml','.yarnrc.yml'])
    results['baseline']['status']='FROZEN'
    for case in relevant:
        target=scratch/name/case['id'];shutil.copytree(baseline,target,ignore=shutil.ignore_patterns('node_modules','.yarn'))
        manifest=json.loads((target/'package.json').read_text())
        for package,versions in case['changes'].items(): manifest['devDependencies'][package]=versions[1]
        if name=='vitesse-lite':
            # The original override must follow the explicitly selected Vite change.
            manifest['resolutions']['vite']=case['changes']['vite'][1]
        (target/'package.json').write_text(json.dumps(manifest,indent=2)+'\n')
        cmd=manager(project['manager'])
        if project['manager']=='npm': cmd+=['install','--package-lock-only','--ignore-scripts','--no-audit','--no-fund','--strict-peer-deps']
        elif project['manager'].startswith('pnpm'): cmd+=['install','--lockfile-only','--ignore-scripts','--strict-peer-dependencies','--config.registry=https://registry.npmjs.org/']
        else: cmd+=['install','--ignore-scripts','--non-interactive','--network-timeout','60000']
        result=run(cmd,target,out/(case['id']+'.log')); result['status']='FROZEN' if not result['exitCode'] else 'BLOCKED'
        result['inputs']=save_inputs(target,HERE/'inputs'/name/case['id'],['package.json',project['lock'],'pnpm-workspace.yaml','.yarnrc.yml'])
        # A failed resolver's unchanged lock is evidence, never a qualified target lock.
        results['targets'][case['id']]=result
    (out/'result.json').write_text(json.dumps(results,indent=2)+'\n')
    return results

def main():
    p=argparse.ArgumentParser();p.add_argument('--sources',type=pathlib.Path,required=True);p.add_argument('--scratch',type=pathlib.Path,required=True);p.add_argument('--project',action='append');a=p.parse_args()
    a.scratch.mkdir(parents=True,exist_ok=False)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(acquire_project,n,a.sources,a.scratch):n for n in a.project or COHORT['projects']}
        for future in concurrent.futures.as_completed(futures):
            name=futures[future]
            try:
                value=future.result();print(json.dumps({'project':name,'baseline':value['baseline']['status'],'targets':{k:v['status'] for k,v in value['targets'].items()}}),flush=True)
            except Exception as e: print(json.dumps({'project':name,'error':str(e)}),flush=True)
if __name__=='__main__':main()
