"""Independent readback. Read source via git blobs without checking out or running product code."""
import ast,base64,collections,configparser,csv,hashlib,io,json,os,re,stat,subprocess,tarfile,tomllib,zipfile
from email.parser import BytesParser
from pathlib import Path,PurePosixPath
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet

if not __debug__:
    raise RuntimeError("This verification requires assertions")
D=Path(__file__).resolve().parent
W=D.parents[1]/'work'
M=W/'mcp-wave2'
C=W/'core-accepted'
A='435cd5be866336cc832aaa37163ba20cf8e58fff'
B='3cca15d1aa968464182fdd6efa172796eb92e873'
H='4369b4b09c4bf62b356168846695654cfa73d0a5'
LOCAL='513132d9063489c1a8bdea68ca2f5ce4d9d3aab7'
P='deploom_mcp/'
R=P+'resources/'
S='skills/deploom-upgrade/'
OLD='0.2.35'
NEW='0.2.36'
RUN=48526769731
PREV_DIR=Path(os.environ.get('DEPLOOM_WAVE1_EVIDENCE','/tmp/wave1-npm-scanKXWhlK'))
def dump(name,value):
    (D/name).write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf8')
def sha(v):return hashlib.sha256(v).hexdigest()
def index(files):return {k:sha(v) for k,v in sorted(files.items())}
def inv(value):return sha(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def git(repo,*args,input=None):
    return subprocess.run(['git','-C',str(repo),*args],input=input,stdout=subprocess.PIPE,check=True).stdout
def rev(repo,name):return git(repo,'rev-parse',name).decode().strip()
def names(repo,commit):
    items=git(repo,'ls-tree','-rz',commit).split(b'\0')
    return {e.split(b'\t',1)[1].decode():e.split(b'\t',1)[0].decode().split() for e in items if e}
def content(repo,tree,chosen):
    selected=sorted(i for i in tree if chosen(i))
    assert all(tree[n][0] in {'100644','100755'} and tree[n][1]=='blob' for n in selected)
    stream=io.BytesIO(git(repo,'cat-file','--batch',input=''.join(tree[k][2]+'\n' for k in selected).encode()))
    out={}
    for path in selected:
        name,kind,size=stream.readline().decode().split()
        data=stream.read(int(size))
        assert stream.read(1)==b'\n' and name==tree[path][2] and kind=='blob'
        assert hashlib.sha1(b'blob '+size.encode()+b'\0'+data).hexdigest()==name
        out[path]=data
    assert stream.read()==b''
    return out
def as_dict(data):
    def strict(pairs):
        assert len(pairs)==len(dict(pairs))
        return dict(pairs)
    return json.loads(data,object_pairs_hook=strict)
def pick(version):
    if version==NEW:return A,'d9f6e149994c9587fe4c375d9e801008bf93e69d','2.0.34'
    assert version==OLD
    return B,'c82cc9ff459960f8e814516ef90a262243df32d6','2.0.33'
def const(data,key):
    return next(ast.literal_eval(x.value) for x in ast.parse(data).body if isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Name) and x.targets[0].id==key)
def core_file(path):
    return ('/' not in path and path!='setup.py' and (path.endswith(('.py','.schema.json')) or path=='VERSION')) or (path.startswith('document_locales/') and path.endswith('.json'))
def expected(version):
    commit,core_revision,skill_version=pick(version)
    m=names(M,commit)
    assert m['upstream/deploom']==['160000','commit',core_revision]
    c=names(C,core_revision)
    core=content(C,c,lambda p:core_file(p) or p=='pyproject.toml')
    core_version=tomllib.loads(core.pop('pyproject.toml').decode())['project']['version']
    assert core_version=='0.1.23'
    source=content(M,m,lambda p:p.startswith((S,'src/'+P,'contracts/','scripts/')) or re.fullmatch(r'tests/test[^/]*\.py',p) or p in ('LICENSE','README.md','README.ru.md','USERGUIDE.md','USERGUIDE.ru.md','docs/SHARING_WITH_COLLEAGUES.md','docs/SHARING_WITH_COLLEAGUES.ru.md','docs/DISTRIBUTION.md','docs/DISTRIBUTION.ru.md','docs/typed-knowledge.md','docs/diagnostics.md','MANIFEST.in','pyproject.toml','setup.py','build_support.py','typescript_bundle.py','release-manifest.json','docs/audits/2026-12-10/wave2/release-readback.json'))
    project=tomllib.loads(source['pyproject.toml'].decode())['project']
    assert project['version']==version==const(source['src/'+P+'__init__.py'],'__version__')
    skill_manifest=as_dict(source[S+'contract.json'])
    skills={k[len(S):]:v for k,v in source.items() if k.startswith(S) and k!=S+'contract.json'}
    assert index(skills)==skill_manifest['files'] and inv(index(skills))==skill_manifest['bundleSha256']
    assert skill_manifest['contractVersion']==skill_version and skill_version in skills['SKILL.md'].decode()
    manifest={'schemaVersion':1,'blueprintSchemaVersion':2,'mcpVersion':version,'core':{'repository':'https://github.com/levencode-labs/deploom-core','revision':core_revision,'version':core_version,'contentSha256':inv(index(core)),'files':index(core)},'skillManifestSha256':sha(source[S+'contract.json']),'skill':{'contractVersion':skill_version,'bundleSha256':inv(index(skills))}}
    for name,path in [('schemaSha256','upgrade-blueprint.schema.json'),('workspaceSchemaSha256','workspace-upgrade-blueprint.schema.json')]:
        manifest[name]=sha(source['contracts/'+path])
    assert manifest==as_dict(source['release-manifest.json'])
    parser=const(source['typescript_bundle.py'],'FILES')
    payload={n[len('src/'):]:b for n,b in source.items() if n.startswith('src/'+P)}
    payload.update({P+'_core/'+n:b for n,b in core.items()})
    payload.update({R+n:b for n,b in source.items() if n.startswith(S) or n in ('release-manifest.json','scripts/check_skill.py','scripts/install_skill.py','scripts/skill_integrity.py')})
    for s in ('upgrade-blueprint.schema.json','workspace-upgrade-blueprint.schema.json'):payload[R+s]=source['contracts/'+s]
    expected_files=index(payload)
    expected_files.update({R+'typescript/'+n:spec[1] for n,spec in parser.items()})
    archive={n:b for n,b in source.items() if n in ('LICENSE','README.md','MANIFEST.in','pyproject.toml','setup.py','build_support.py','typescript_bundle.py','release-manifest.json','scripts/check_skill.py','scripts/install_skill.py','scripts/skill_integrity.py','scripts/runtime_guard.py','scripts/smoke_wheel.py','contracts/upgrade-blueprint.schema.json','contracts/workspace-upgrade-blueprint.schema.json') or n.startswith((S,'src/'+P,'tests/'))}
    archive.update({'upstream/deploom/'+n:b for n,b in core.items()})
    archive_files=index(archive)
    archive_files.update({'vendor/typescript/'+n:spec[1] for n,spec in parser.items()})
    details=dict(mcp=version,commit=commit,tree=rev(M,commit+'^{tree}'),coreRevision=core_revision,coreVersion=core_version,coreLegacyVersion=core['VERSION'].decode().strip(),coreFiles=len(core),coreInventorySha256=inv(index(core)),skillContract=skill_version,skillFilesWithoutContract=len(skills),skillBundleSha256=inv(index(skills)),skillContractSha256=manifest['skillManifestSha256'],manifestSha256=sha(source['release-manifest.json']),blueprintSchemaSha256=manifest['schemaSha256'],workspaceSchemaSha256=manifest['workspaceSchemaSha256'],typescriptVersion=const(source['typescript_bundle.py'],'VERSION'),typescriptFiles=len(parser),wheelPackageFiles=len(expected_files),wheelPackageInventorySha256=inv(expected_files),sdistInputs=len(archive_files),sdistInputInventorySha256=inv(archive_files))
    return dict(wheel=expected_files,archive=archive_files,identity=details,project=project,parser=parser,source=source)
def delta(before,after):
    return dict(added=sorted(after.keys()-before.keys()),removed=sorted(before.keys()-after.keys()),modified=sorted(k for k in before.keys()&after.keys() if before[k]!=after[k]),unchanged=sum(1 for k in before.keys()&after.keys() if before[k]==after[k]))
def check_paths(items):
    assert len(items)==len(set(map(str.casefold,items)))
    for name in items:
        assert name and not name.startswith('/') and not '\\' in name and not ':' in name and not any(s in {'','.','..'} for s in name.split('/')),name
def read_zip(buf):
    with zipfile.ZipFile(io.BytesIO(buf)) as z:
        check_paths(z.namelist())
        assert sum(i.file_size for i in z.infolist())<128*1024**2
        assert all(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 for i in z.infolist())
        return {n:z.read(n) for n in z.namelist()}
def matches(actual,target):
    assert index(actual)==target,delta(target,index(actual))
def verify_wheel(data,expected,old=False):
    details=expected['identity']
    source=expected['source']
    version=details['mcp']
    info='deploom_mcp-'+version+'.dist-info/'
    w=read_zip(data)
    rows=list(csv.reader(io.StringIO(w[info+'RECORD'].decode())))
    assert len(w)==len(rows) and set(i[0] for i in rows)==set(w)
    for filename,digest,size in rows:
        if filename==info+'RECORD':assert digest==size==''
        else:
            assert digest=='sha256='+base64.urlsafe_b64encode(hashlib.sha256(w[filename]).digest()).decode().rstrip('=') and int(size)==len(w[filename]),filename
    md={n[len(info):]:v for n,v in w.items() if n.startswith(info)}
    assert set(md)=={'licenses/LICENSE','METADATA','WHEEL','entry_points.txt','top_level.txt','RECORD'}
    package={n:v for n,v in w.items() if not n.startswith(info)}
    diff=delta(expected['wheel'],index(package))
    converted=[]
    if old and diff['modified']:
        for name in diff['modified']:
            assert name.startswith(P) and sha(package[name].replace(b'\r\n',b'\n'))==expected['wheel'][name],name
            converted.append(name)
        package={n:(v.replace(b'\r\n',b'\n') if n in converted else v) for n,v in package.items()}
    matches(package,expected['wheel'])
    for f,spec in expected['parser'].items():assert len(package[R+'typescript/'+f])==spec[0]
    assert as_dict(package[R+'typescript/package.json'])['version']==details['typescriptVersion']
    project=expected['project']
    meta=BytesParser().parsebytes(md['METADATA'])
    assert meta['Name']==project['name'] and meta['Version']==project['version'] and meta['Summary']==project['description']
    assert SpecifierSet(meta['Requires-Python'])==SpecifierSet(project['requires-python'])
    assert sorted(str(Requirement(i)) for i in meta.get_all('Requires-Dist'))==sorted(str(Requirement(i)) for i in project['dependencies'])
    assert meta['License-Expression']==project['license'] and md['licenses/LICENSE'].replace(b'\r\n',b'\n')==source['LICENSE']
    assert md['METADATA'].replace(b'\r\n',b'\n').split(b'\n\n',1)[1].rstrip()==source['README.md'].rstrip()
    assert md['top_level.txt']==b'deploom_mcp\n'
    wheel_meta=BytesParser().parsebytes(md['WHEEL'])
    assert wheel_meta['Root-Is-Purelib']=='true' and wheel_meta['Tag']=='py3-none-any'
    entry=configparser.ConfigParser(interpolation=None)
    entry.read_string(md['entry_points.txt'].decode())
    assert entry.sections()==['console_scripts'] and dict(entry['console_scripts'])==project['scripts']
    summary=dict(sha256=sha(data),bytes=len(data),entries=len(w),recordHashes=len(rows)-1,metadataFiles=len(md),packageFiles=len(package),sourceLineEndingConversions=converted,generator=wheel_meta['Generator'],rawPackageInventorySha256=inv({n:sha(v) for n,v in w.items() if n.startswith(P)}))
    return summary,md
def source_tar(raw,version):
    base='deploom_mcp-'+version
    files={}
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as t:
        rows=t.getmembers()
        check_paths([row.name for row in rows])
        assert sum(row.size for row in rows)<128*1024**2
        for row in rows:
            assert row.name==base or row.name.startswith(base+'/')
            assert row.isfile() or row.isdir()
            if row.isfile():files[row.name[len(base)+1:]]=t.extractfile(row).read()
    return files
def verify_tar(raw,expected,md):
    data=source_tar(raw,expected['identity']['mcp'])
    egg='src/deploom_mcp.egg-info/'
    generated={'PKG-INFO','setup.cfg',*(egg+n for n in ('PKG-INFO','SOURCES.txt','dependency_links.txt','entry_points.txt','requires.txt','top_level.txt'))}
    assert set(data)==set(expected['archive'])|generated
    matches({n:v for n,v in data.items() if n not in generated},expected['archive'])
    assert data['PKG-INFO']==data[egg+'PKG-INFO']==md['METADATA']
    assert data['setup.cfg']==b'[egg_info]\ntag_build = \ntag_date = 0\n\n'
    assert data[egg+'dependency_links.txt']==b'\n'
    assert data[egg+'entry_points.txt']==md['entry_points.txt']
    assert data[egg+'top_level.txt']==md['top_level.txt']
    requirements=data[egg+'requires.txt'].decode().splitlines()
    assert [str(Requirement(v)) for v in requirements]==[str(Requirement(v)) for v in expected['project']['dependencies']]
    src=data[egg+'SOURCES.txt'].decode().splitlines()
    assert len(set(src))==len(src)
    assert set(src)=={n for n in data if not n.startswith(('upstream/deploom/','vendor/typescript/',S))}-{'setup.cfg','PKG-INFO'}
    return dict(bytes=len(raw),sha256=sha(raw),regularFiles=len(data),inputs=len(expected['archive']),generatedMetadataFiles=len(generated),testFiles=sum(n.startswith('tests/') for n in data),allFilesInventorySha256=inv(index(data)))
def refs(file):
    return {name:commit for commit,name in (s.split() for s in (D/file).read_text().splitlines())}
def check_docs(expected):
    checked=[]
    for topic in ('README','USERGUIDE','docs/DISTRIBUTION','docs/SHARING_WITH_COLLEAGUES'):
        for ext in ('.md','.ru.md'):
            path=topic+ext
            doc=expected['source'][path].decode()
            assert NEW in doc and '0.2.35' not in doc and '2.0.33' not in doc
            if topic in ('README','USERGUIDE'):assert '2.0.34' in doc
            if topic=='README':assert 'd9f6e149994c' in doc and '0.1.23' in doc and 'docs/diagnostics.md' in doc and 'docs/typed-knowledge.md' in doc
            if topic=='USERGUIDE':assert 'https://github.com/levencode-labs/deploom-mcp/releases/download/v0.2.36/deploom_mcp-0.2.36-py3-none-any.whl' in doc
            if topic=='docs/DISTRIBUTION':assert 'dist/deploom_mcp-0.2.36-py3-none-any.whl' in doc
            if topic=='docs/SHARING_WITH_COLLEAGUES':assert 'deploom-mcp==0.2.36' in doc
            checked.append(path)
    for path,phrases in [('docs/typed-knowledge.md',('APPLICABLE','NOT_APPLICABLE','UNKNOWN','/v4/','/v3/','/v2/')),('docs/diagnostics.md',('get_installed_state','deploom diagnose','deploom cache refresh')),(S+'SKILL.md',('2.0.34','UNKNOWN','NOT_APPLICABLE','verification'))]:
        assert all(p in expected['source'][path].decode() for p in phrases)
        checked.append(path)
    return index({k:expected['source'][k] for k in checked})
def read_artifacts(evidence):
    assert evidence['event']=='push' and evidence['commit']==A and evidence['runId']==RUN and evidence['repo']=='levencode-labs/deploom-mcp'
    runs={r['id']:r for r in evidence['workflow_runs']}
    assert runs[RUN]['name']=='ci' and runs[48526769828]['name']=='audit-native'
    assert all(r['status']=='completed' and r['conclusion']=='success' for r in runs.values())
    jobs=evidence['jobs']
    assert len(jobs)==13 and all(j['run_id']==RUN and j['status']=='completed' and j['conclusion']=='success' for j in jobs)
    job,=[j for j in jobs if j['name']=='test (ubuntu-latest, 3.13)']
    for part in ('Full test suite','Versioned Skill and release resources','Build sdist and wheel','Retain the exact installed','Retain installed Stage C','Skill installer','Replay all 32'):
        assert any(s['name'].startswith(part) and s['conclusion']=='success' for s in job['steps'])
    output={}
    for row in evidence['artifacts']:
        w=row['workflow_run']
        assert w['head_sha']==A and w['head_branch']=='main' and w['id']==RUN and w['repository_id']==w['head_repository_id']==1431310696
        raw=(D/(str(row['id'])+'.zip')).read_bytes()
        assert not row['expired'] and 'sha256:'+sha(raw)==row['digest'] and len(raw)==row['size_in_bytes']
        assert row['name'] not in output
        output[row['name']]=(row['id'],read_zip(raw))
    return output
def stage_receipts(artifacts,expected,wheel):
    ident=expected['identity']
    stage,react=[],[]
    for name,(aid,files) in artifacts.items():
        if name.startswith('react-workspace-'):
            r=as_dict(files['react-workspace-smoke/report.json'])
            assert r['coreRevision']==ident['coreRevision'] and r['appSsr']==r['legacySsr']==r['npmLs']=='PASS'
            assert r['nativeLock']=='RESOLUTION_PASSED' and r['isolatedApply']=='APPLIED'
            assert as_dict(files['workspace-campaign-smoke/report.json'])['status']=='P01_FIXTURE_PASSED'
            assert as_dict(files['workspace-path-smoke/report.json'])['status']=='P02_FIXTURE_PASSED'
            react.append(dict(artifactId=aid,name=name,summary=r))
        elif 'installed-user-path' in name:
            assert set(files)=={'stage-c-installed-user-path.json'}
            row=as_dict(files['stage-c-installed-user-path.json'])
            assert row['status']=='PASS' and row['runtime']['origin']=='INSTALLED_WHEEL' and row['runtime']['version']==NEW
            for mod,digest in row['runtime']['moduleSha256'].items():
                path=P+'__init__.py' if mod=='deploom_mcp' else mod.replace('.','/')+'.py'
                assert expected['wheel'][path]==digest
            assert row['productionReleaseAcceptance'] is False and row['productionSignatureAcceptance'] is False
            assert row['fixtureChildNetwork']=='FORBIDDEN' and row['mcpStdio']['initialized'] and row['localStateUnchanged']
            diag=row['diagnostics']
            rt=diag['runtime']
            assert rt['status']=='READY' and rt['installedWheel'] and rt['coreIntegrity']=='MATCHES_RELEASE_INVENTORY'
            assert rt['distributionVersion']==rt['manifestMcpVersion']==rt['mcpVersion']==NEW
            assert rt['coreRevision']==ident['coreRevision'] and rt['coreInventorySha256']==ident['coreInventorySha256']
            assert rt['coreVersion']==ident['coreVersion'] and rt['coreProductVersion']==ident['coreLegacyVersion']
            assert rt['skill']['bundleSha256']==ident['skillBundleSha256'] and rt['skill']['manifestSha256']==ident['skillContractSha256']
            assert rt['skill']['contractVersion']==ident['skillContract'] and rt['skill']['verifiedFiles']==ident['skillFilesWithoutContract']
            assert rt['skill']['status']=='MATCHES_RELEASE_INVENTORY' and rt['skill']['loadedByClient']=='NOT_OBSERVED'
            assert rt['sourceIdentity']['manifestSha256']==ident['manifestSha256'] and rt['sourceIdentity']['publication']=='NOT_CHECKED'
            archive=rt['sourceIdentity']['archiveSha256']
            assert rt['installOrigin']['archiveSha256']==archive
            if name=='stage-c-installed-user-path-ubuntu-latest-py3.13':assert wheel['sha256']==archive
            src={k:v.get('status') for k,v in diag['sources'].items()}
            assert src=={'knowledgeV1':'UNKNOWN','knowledgeV2':'READY','knowledgeV3':'READY','knowledgeV4':'NOT_CONFIGURED','osv':'UNKNOWN','privateKnowledge':'NOT_CONFIGURED'}
            assert diag['status']=='PARTIAL' and row['defaultAnchorStartup']['initialized']
            stage.append(dict(name=name,artifactId=aid,python=rt['pythonVersion'],status=row['status'],runtime=rt['status'],diagnostics=diag['status'],sources=src,wheelSha256=archive,exactUploadedWheel=archive==wheel['sha256']))
    assert len(stage)==7 and len(react)==2 and sum(r['exactUploadedWheel'] for r in stage)==1
    return stage,react
def main():
    current=expected(NEW)
    prior=expected(OLD)
    assert dict(current['project'],version=OLD)==prior['project']
    idn=current['identity']
    assert idn['tree']==rev(M,LOCAL+'^{tree}')==rev(M,H+'^{tree}')
    assert git(M,'show','-s','--format=%P',A).decode().strip().split()==[B,H]
    assert git(M,'diff','--name-only',B,A,'--','.github/workflows/release.yml','scripts/release_ci.py','scripts/component_release.py')==b''
    core=refs('core-refs.txt')
    mcp=refs('mcp-refs.txt')
    assert core['refs/tags/v0.1.23^{}']==idn['coreRevision']
    assert mcp['refs/heads/main']==A and mcp['refs/tags/v0.2.35^{}']==B and 'refs/tags/v0.2.36' not in mcp
    old_meta=as_dict((PREV_DIR/'mcp.json').read_bytes())['components'][0]
    assert old_meta['hostImmutable'] and old_meta['commit']==B and old_meta['coreRevision']==prior['identity']['coreRevision']
    old_file='deploom_mcp-0.2.35-py3-none-any.whl'
    old_raw=(PREV_DIR/old_file).read_bytes()
    assert old_meta['assets'][old_file]['digest']=='sha256:'+sha(old_raw) and sha(old_raw)=='b5f0d55a716e61e16b9a765f28ee52f32c54cf882abb4cc97e1a42e50c947269'
    old_wheel,_=verify_wheel(old_raw,prior,old=True)
    for k in ('manifestSha256','skillContractSha256','skillBundleSha256','skillContract','coreFiles'):assert old_meta[k]==prior['identity'][k]
    evidence=as_dict((D/'github-evidence.json').read_bytes())
    artifacts=read_artifacts(evidence)
    aid,dist=artifacts['installed-candidate-distributions']
    assert aid==16395073782
    wn='deploom_mcp-0.2.36-py3-none-any.whl'
    tn='deploom_mcp-0.2.36.tar.gz'
    assert set(dist)=={wn,tn}
    wheel,md=verify_wheel(dist[wn],current)
    tar=verify_tar(dist[tn],current,md)
    stage,react=stage_receipts(artifacts,current,wheel)
    seen=as_dict(current['source']['docs/audits/2026-12-10/wave2/release-readback.json'])
    assert seen['coreInventorySha256']==idn['coreInventorySha256'] and seen['sourceIdentity']['manifestSha256']==idn['manifestSha256']
    assert seen['skill']['bundleSha256']==idn['skillBundleSha256']
    previous_pr=read_zip((D.parent/'mcp90-ci/16388850741.zip').read_bytes())
    assert read_zip(previous_pr[wn])==read_zip(dist[wn])
    assert source_tar(previous_pr[tn],NEW)==source_tar(dist[tn],NEW)
    compared=delta(prior['wheel'],current['wheel'])
    old_raw_hashes={n:sha(v) for n,v in read_zip(old_raw).items() if n.startswith(P)}
    actual_delta=delta(old_raw_hashes,current['wheel'])
    dump('candidate-wheel-inputs.json',current['wheel'])
    dump('candidate-sdist-inputs.json',current['archive'])
    dump('package-changes.json',{'canonical':compared,'raw':actual_delta})
    dump('stage-c.json',stage)
    dump('react.json',react)
    dump('docs-sha256.json',check_docs(current))
    dump('prior-release.json',old_meta)
    report=dict(status='CANDIDATE_VERIFIED',releaseSequence="AFTER_WAVE_ONE",firstWaveCompletionAssessed=False,repository=evidence['repo'],mainAtRead=A,releaseTagPresentAtRead=False,sourceTreeMatches=[LOCAL,H],previous=prior['identity'],candidate=idn,previousPublishedWheel=old_wheel,ciWheel=wheel,ciSourceArchive=tar,ciArtifact=aid,mainRun=RUN,auditRun=48526769828,successfulWorkflows=len(evidence['workflow_runs']),successfulJobs=len(evidence['jobs']),stageCPass=len(stage),reactScenariosPass=len(react),pr90PreviousArtifact=16388850741,pr90UnpackedWheelAndSourceIdentical=True,generatedReleaseManifestMatches=True,dependenciesAndCommandsUnchanged=True,docsChecked=len(check_docs(current)),canonicalDelta={k:len(v) if isinstance(v,list) else v for k,v in compared.items()},rawPackageDelta={k:len(v) if isinstance(v,list) else v for k,v in actual_delta.items()},disclosures=['Push CI artifacts are candidates. Component release rebuilds tagged assets on a separate runner.','Stage C uses an ephemeral test signer. No production signature, publication, v4 activation or client Skill reload was tested.','The prior tagged Windows wheel uses CRLF in four package resources. Source comparison normalizes CRLF there only. Wheel RECORD always uses raw bytes.'])
    dump('verification.json',report)
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
