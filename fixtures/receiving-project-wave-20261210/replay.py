"""Replay a frozen real receiving project; no resolver or cohort changes are allowed."""
from __future__ import annotations
import argparse, hashlib, io, json, os, pathlib, platform, re, shutil, subprocess, sys, tarfile, time
HERE=pathlib.Path(__file__).resolve().parent
COHORT=json.loads((HERE/'cohort-v1.json').read_text())

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def describe(path,root): return {'path':str(path.relative_to(root)).replace('\\','/'),'bytes':path.stat().st_size,'sha256':digest(path)}
def verify_file(path,expected):
    if digest(path)!=expected: raise ValueError('INPUT_DIGEST_MISMATCH')
def manager(name):
    if name=='npm':name='npm11'
    root=HERE/'tools/node_modules'/name
    data=json.loads((root/'package.json').read_text());binary=data['bin']
    if isinstance(binary,dict):binary=binary.get('npm') or binary.get('pnpm') or binary.get('yarn') or next(iter(binary.values()))
    return ['node',str(root/binary)]
def invoke(command,cwd,output,env=None,timeout=600):
    start=time.monotonic()
    try:
        p=subprocess.run(command,cwd=cwd,env={**os.environ,'CI':'true','PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD':'1',**(env or {})},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
        code,raw=p.returncode,p.stdout
    except subprocess.TimeoutExpired as e:code,raw=124,(e.stdout or b'')+b'\nEXECUTION_TIMEOUT\n'
    except OSError as e:code,raw=127,str(e).encode()
    output.write_bytes(raw)
    return {'command':command,'exitCode':code,'seconds':round(time.monotonic()-start,3),'log':describe(output,output.parent.parent)}
def source_copy(source,sha,target):
    found=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
    if found!=sha: raise ValueError('SOURCE_IDENTITY_MISMATCH')
    archive=subprocess.check_output(['git','-C',str(source),'-c','core.autocrlf=false','archive',sha])
    target.mkdir(parents=True,exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:tar.extractall(target,filter='data')
    return hashlib.sha256(archive).hexdigest()
def patch_inputs(destination,entries):
    for item in entries:
        source=HERE/item['path'];verify_file(source,item['sha256'])
        target=destination/item['sourcePath'];target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
def install_command(name):
    cmd=manager(name)
    if name=='npm':return cmd+['ci','--ignore-scripts','--no-audit','--no-fund','--strict-peer-deps','--registry=https://registry.npmjs.org/']
    if name.startswith('pnpm'):return cmd+['install','--frozen-lockfile','--ignore-scripts','--config.registry=https://registry.npmjs.org/']
    return cmd+['install','--frozen-lockfile','--ignore-scripts','--non-interactive','--network-timeout','60000']
def resolution_identities(root):
    data=json.loads((root/'package.json').read_text());result={}
    for name in sorted(set(data.get('dependencies',{}))|set(data.get('devDependencies',{}))):
        path=root/'node_modules'/name/'package.json'
        if path.is_file():
            value=json.loads(path.read_text());result[name]={'name':value.get('name'),'version':value.get('version'),'manifestSha256':digest(path)}
    return result

def phase(case,project,name,source,scratch,output,inputs,repair=None,browsers=()):
    folder=scratch/name; logs=output/name;logs.mkdir()
    result={'phase':name,'inputs':inputs,'commands':[],'status':'UNKNOWN'}
    result['sourceArchiveSha256']=source_copy(source,project['commit'],folder);patch_inputs(folder,inputs)
    prerequisite=HERE/'baseline-repairs'/(case['project']+'.patch')
    if prerequisite.exists():
        result['baselinePrerequisitePatch']=describe(prerequisite,HERE)
        p=invoke(['git','apply','--whitespace=nowarn',str(prerequisite)],folder,logs/'baseline-prerequisite.log');result['commands'].append(p)
        if p['exitCode']:result['status']='BASELINE_PREREQUISITE_FAILED';return result
    observer=HERE/'browser-observers'/(case['id']+'.patch')
    if observer.exists():
        result['browserObserver']=describe(observer,HERE)
        p=invoke(['git','apply','--whitespace=nowarn',str(observer)],folder,logs/'observer.log');result['commands'].append(p)
        if p['exitCode']:result['status']='OBSERVER_FAILED';return result
    if repair:
        result['patch']=describe(repair,HERE)
        p=invoke(['git','apply','--whitespace=nowarn',str(repair)],folder,logs/'patch.log');result['commands'].append(p)
        if p['exitCode']:result['status']='PATCH_FAILED';return result
    lock=folder/project['lock'];before=digest(lock)
    p=invoke(install_command(project['manager']),folder,logs/'install.log');result['commands'].append(p)
    result['lockSha256']=digest(lock)
    if result['lockSha256']!=before:result['status']='LOCK_CHANGED';return result
    if p['exitCode']:
        result['status']='INSTALL_BLOCKED';return result
    result['installedDependencies']=resolution_identities(folder)
    selected={k:v[0 if name=='baseline' else 1] for k,v in case['changes'].items()}
    for package,version in selected.items():
        if result['installedDependencies'].get(package,{}).get('version')!=version:
            result['status']='INSTALLED_IDENTITY_MISMATCH';result['mismatch']={'package':package,'expected':version};return result
    for i,command in enumerate(case['checks']):
        actual=manager(project['manager'])+command[1:] if command[0]=='MANAGER' else command
        environment=dict(case.get('env',{}))
        if case['id']=='V02':environment['DEPLOOM_BROWSER_RECEIPT']=str((logs/'chromium.json').resolve())
        p=invoke(actual,folder,logs/f'check-{i:02d}.log',environment);result['commands'].append(p)
        if p['exitCode']:
            result['status']='CHECK_FAILED';return result
    if case['id']=='V02':
        observed=json.loads((logs/'chromium.json').read_text())
        log=(logs/'check-02.log').read_text(errors='replace')
        if observed['engine']!='chromium' or not observed['production'] or '3 passed' not in log or '3 skipped' not in log:
            result['status']='BROWSER_FAILED';return result
    if case.get('browser'):
        for browser in browsers:
            p=invoke(['node',str(HERE/'browser.cjs'),str(folder),browser,str(logs/(browser+'.json'))],folder,logs/(browser+'.log'));result['commands'].append(p)
            if p['exitCode']:result['status']='BROWSER_FAILED';return result
    result['outputs']=[describe(p,folder) for p in sorted(folder.glob('dist/**/*')) if p.is_file()]
    result['lockAfterChecksSha256']=digest(lock)
    if result['lockAfterChecksSha256']!=before:result['status']='LOCK_CHANGED';return result
    result['status']='PASS';return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--case',required=True);p.add_argument('--source',type=pathlib.Path,required=True);p.add_argument('--scratch',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);p.add_argument('--browsers',default='chromium,firefox,webkit');a=p.parse_args()
    case=next(c for c in COHORT['cases'] if c['id']==a.case);project=COHORT['projects'][case['project']]
    a.output.mkdir(parents=True,exist_ok=False);a.scratch.mkdir(parents=True,exist_ok=False)
    report={'schema':1,'runnerSha256':digest(HERE/'replay.py'),'toolsLockSha256':digest(HERE/'tools/package-lock.json'),'caseId':a.case,'cohortSha256':digest(HERE/'cohort-v1.json'),'matrixSha256':digest(HERE/'matrix-v1.json'),'repository':project['repository'],'sourceCommit':project['commit'],'platform':platform.system(),'architecture':platform.machine(),'node':subprocess.check_output(['node','--version'],text=True).strip(),'manager':project['manager'],'managerVersion':subprocess.check_output(manager(project['manager'])+['--version'],text=True).strip(),'scope':case['scope'],'requestedBrowsers':a.browsers.split(',') if case.get('browser') or a.case=='V02' else [],'phases':[],'negativeControls':[],'status':'UNKNOWN'}
    try:
        addendum=json.loads((HERE/'infrastructure-addendum-v1.json').read_text())
        report['addendumSha256']=digest(HERE/'infrastructure-addendum-v1.json')
        report['sourceTree']=subprocess.check_output(['git','-C',str(a.source),'rev-parse','HEAD^{tree}'],text=True).strip()
        if report['sourceTree']!=addendum['sourceTrees'][case['project']]:raise ValueError('SOURCE_TREE_MISMATCH')
        report['provenance']={key:os.environ.get(key) for key in ('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','RECEIVING_IMAGE','RECEIVING_CELL','ImageOS','ImageVersion')}
        report['osRelease']=platform.release()
        if report['node']!='v'+COHORT['toolchain']['node'] or report['managerVersion']!=project['managerVersion']:raise ValueError('TOOLCHAIN_IDENTITY_MISMATCH')
        acquisition=json.loads((HERE/'acquisition'/case['project']/'result.json').read_text())
        # Every row tests the actual evidence boundary: the same lock with a wrong digest must refuse.
        first=next(x for x in acquisition['baseline']['inputs'] if x['sourcePath']==project['lock']);path=HERE/first['path']
        try:verify_file(path,'0'*64)
        except ValueError as e:report['negativeControls'].append({'kind':'wrong-lock-digest','status':'PASS','reason':str(e),'artifactSha256':digest(path)})
        else:raise ValueError('NEGATIVE_CONTROL_ACCEPTED_BAD_DIGEST')
        b=phase(case,project,'baseline',a.source,a.scratch,a.output,acquisition['baseline']['inputs'],browsers=a.browsers.split(','));report['phases'].append(b)
        target=acquisition['targets'].get(a.case)
        if b['status']!='PASS':report['status']='BASELINE_BLOCKED'
        elif not target or target['status']!='FROZEN':
            report['status']='TARGET_RESOLUTION_BLOCKED';report['acquisition']=target
            repair_inputs=HERE/'acquisition'/case['project']/(a.case+'-repair1.json')
            if repair_inputs.exists():
                inputs=json.loads(repair_inputs.read_text())
                report['repairInputAcquisition']=inputs
                if inputs['status']=='FROZEN':
                    report['phases'].append({'phase':'target-resolution','status':'RESOLUTION_FAILED','commands':[target],'inputs':target['inputs']})
                    repair=HERE/'repairs'/(a.case+'.patch')
                    fixed=phase(case,project,'repaired',a.source,a.scratch,a.output,inputs['inputs'],repair=repair if repair.exists() else None,browsers=a.browsers.split(','))
                    fixed['dependencyRepair']={'reason':inputs['reason'],'changedDependencies':inputs['changedDependencies']}
                    report['phases'].append(fixed)
                    report['status']='PASS_REPAIRED' if fixed['status']=='PASS' else 'FAIL';report['evidenceLevel']='typecheck' if a.case.startswith('T') else 'behavior'
        else:
            t=phase(case,project,'target',a.source,a.scratch,a.output,target['inputs'],browsers=a.browsers.split(','));report['phases'].append(t)
            if t['status']=='PASS':report['status']='NO_CHANGE';report['evidenceLevel']='typecheck' if a.case.startswith('T') else 'behavior'
            else:
                repair=HERE/'repairs'/(a.case+'.patch')
                if repair.exists():
                    fixed=phase(case,project,'repaired',a.source,a.scratch,a.output,target['inputs'],repair=repair,browsers=a.browsers.split(','));report['phases'].append(fixed)
                    report['status']='PASS_REPAIRED' if fixed['status']=='PASS' else 'FAIL';report['evidenceLevel']='typecheck' if a.case.startswith('T') else 'behavior'
                else:report['status']='FAIL'
    except Exception as e:report['status']='BLOCKED';report['error']={'type':type(e).__name__,'message':str(e)}
    finally:
        report['files']=[describe(path,a.output) for path in sorted(a.output.rglob('*')) if path.is_file()]
        (a.output/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({k:report.get(k) for k in ['caseId','status','platform','architecture','error']}))
    return 0 if report['status'] in ['NO_CHANGE','PASS_REPAIRED'] else 1
if __name__=='__main__':sys.exit(main())
