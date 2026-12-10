"""Validate complete declared cells without converting missing/failing results to GO."""
from __future__ import annotations
import hashlib, json, pathlib, sys
HERE=pathlib.Path(__file__).resolve().parent
PASS={'NO_CHANGE','PASS_REPAIRED'}
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def validate(report,root,case,project,cell):
    if report.get('runnerSha256')!=sha(HERE/'replay.py') or report.get('toolsLockSha256')!=sha(HERE/'tools/package-lock.json'):raise ValueError('RUNNER_IDENTITY_MISMATCH')
    if report['caseId']!=case['id'] or report['sourceCommit']!=project['commit']:raise ValueError('SOURCE_IDENTITY_MISMATCH')
    if report['cohortSha256']!=sha(HERE/'cohort-v1.json') or report['matrixSha256']!=sha(HERE/'matrix-v1.json'):raise ValueError('PLAN_IDENTITY_MISMATCH')
    if report['node']!='v'+cell['node'] or report['managerVersion']!=cell['managerVersion']:raise ValueError('TOOLCHAIN_IDENTITY_MISMATCH')
    expected_os={'linux':'Linux','win32':'Windows','darwin':'Darwin'}[cell['platform']]
    if report['platform']!=expected_os:raise ValueError('NATIVE_PLATFORM_MISMATCH')
    accepted_arch={'x64':{'x86_64','AMD64','amd64'},'arm64':{'arm64','aarch64'}}[cell['arch']]
    if report['architecture'] not in accepted_arch:raise ValueError('NATIVE_ARCHITECTURE_MISMATCH')
    for item in report['files']:
        p=root/item['path']
        if p.is_absolute() and not p.resolve().is_relative_to(root.resolve()):raise ValueError('RECEIPT_PATH_ESCAPE')
        if not p.resolve().is_relative_to(root.resolve()):raise ValueError('RECEIPT_PATH_ESCAPE')
        if not p.is_file() or p.stat().st_size!=item['bytes'] or sha(p)!=item['sha256']:raise ValueError('RECEIPT_CONTENT_MISMATCH')
    if report['status'] in PASS:
        phases=report['phases']
        prerequisite=HERE/'baseline-repairs'/(case['project']+'.patch')
        if prerequisite.exists():
            for phase in [phases[0],phases[-1]]:
                if phase.get('baselinePrerequisitePatch',{}).get('sha256')!=sha(prerequisite):raise ValueError('BASELINE_PREREQUISITE_MISMATCH')
        if len(phases)<2 or phases[0]['status']!='PASS' or phases[-1]['status']!='PASS':raise ValueError('MISSING_BASELINE_OR_FINAL_PASS')
        if not any(n.get('kind')=='wrong-lock-digest' and n.get('status')=='PASS' for n in report['negativeControls']):raise ValueError('MISSING_NEGATIVE_CONTROL')
        for phase in [phases[0],phases[-1]]:
            if any(cmd['exitCode']!=0 for cmd in phase['commands']):raise ValueError('PROMOTED_FAILED_COMMAND')
            indexed={f['path']:(f['bytes'],f['sha256']) for f in report['files']}
            for cmd in phase['commands']:
                log=cmd['log']
                if indexed.get(log['path'])!=(log['bytes'],log['sha256']):raise ValueError('UNBOUND_COMMAND_LOG')
            if len(phase['commands'])<len(case['checks'])+1:raise ValueError('MISSING_DECLARED_CHECK')
            if phase['lockSha256']!=phase['lockAfterChecksSha256']:raise ValueError('LOCK_CHANGED')
        if report['status']=='PASS_REPAIRED' and not (phases[-1].get('patch') or phases[-1].get('dependencyRepair')):raise ValueError('MISSING_REPAIR_PATCH')
        if case.get('browser'):
            for phase in [phases[0],phases[-1]]:
                for engine in cell['browsers']:
                    p=root/phase['phase']/(engine+'.json')
                    if not p.is_file() or json.loads(p.read_text()).get('status')!='PASS':raise ValueError('MISSING_BROWSER_RECEIPT')
    return report['status']
def collect(source,output):
    output.mkdir(parents=True,exist_ok=False)
    cohort=json.loads((HERE/'cohort-v1.json').read_text());matrix=json.loads((HERE/'matrix-v1.json').read_text());rows=[]
    for cell in matrix['rows']:
        case=next(x for x in cohort['cases'] if x['id']==cell['case']);project=cohort['projects'][case['project']]
        reports=list(source.glob('receiving-'+cell['id']+'-attempt-*/receipt.json'))
        row={'cell':cell['id'],'case':cell['case'],'status':'MISSING','inputs':cell}
        if len(reports)==1:
            p=reports[0]
            try:
                report=json.loads(p.read_text());row['status']=validate(report,p.parent,case,project,cell);row['receipt']={'path':str(p.relative_to(source)),'sha256':sha(p),'bytes':p.stat().st_size}
            except Exception as e:row['status']='REJECTED';row['reason']=str(e)
        elif len(reports)>1:row['status']='AMBIGUOUS';row['reason']='Multiple attempts must be reviewed separately, never silently overwritten.'
        rows.append(row)
    result={'schema':1,'status':'PASS' if all(r['status'] in PASS for r in rows) else 'INCOMPLETE','cohortSha256':sha(HERE/'cohort-v1.json'),'matrixSha256':sha(HERE/'matrix-v1.json'),'cells':rows,'managerRows':[{**r,'status':'PENDING_SEPARATE_MANAGER_RECEIPT'} for r in matrix['managerRows']]}
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    manifest=[{'path':str(p.relative_to(source)),'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(source.rglob('*')) if p.is_file()]
    (output/'manifest.json').write_text(json.dumps({'schema':1,'files':manifest},indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['status','cohortSha256']}));return 0 if result['status']=='PASS' else 1
if __name__=='__main__':sys.exit(collect(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2])))
