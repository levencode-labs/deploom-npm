"""Re-extract direct, stable-version transitions from immutable public Git pairs.

Run `python extract_training.py verify` next to training.jsonl. Uses Git and
PyYAML 6.0.3. Does not install, execute or import upstream project code.
"""
import argparse, collections, concurrent.futures, hashlib, json, re, subprocess, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
SECTIONS = ('dependencies','devDependencies','optionalDependencies')
LOCKS = ('package-lock.json','pnpm-lock.yaml','yarn.lock')
VERSION = re.compile(r'^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$')
GROUPS = {
    'storybook':r'storybook|chromatic',
    'pwa':r'workbox|(^|-)pwa($|-)|service-worker',
    'routing':r'(?:react|tanstack|vue|next|remix|wouter|unplugin).*router|^react-router|^@remix-run/',
    'lint':r'eslint|prettier|oxlint|oxfmt|biome|lint-staged',
    'css':r'css|sass|stylelint|tailwind|less($|-)|autoprefixer|^@emotion/|^styled-components|^style-loader',
    'testing':r'jest|vitest|playwright|testing-library|jsdom|happy-dom|mocha|test-utils|cypress|puppeteer|uvu|^chai$|^msw$',
    'react':r'^(?:react|react-dom|react-is|@types/react.*|react-refresh|react-hook-form|react-redux|react-test-renderer|@vitejs/plugin-react.*)$',
    'typescript':r'typescript|^ts-|tsc-|tsd$|^tsx$|typedoc|^vue-tsc',
    'node-workspaces':r'^@types/node$|^node$|^@npmcli/|^npm$|^pnpm$|^@pnpm/|^@yarnpkg/|^yarn$|^lerna|^turbo|workspaces?|^@changesets/|^nx$|^@nx/',
    'build':r'vite|webpack|rollup|rolldown|esbuild|swc|babel|parcel|tsup|unbuild|^nuxt|^@nuxt|svelte|astro|rspack|^next$|^vue$|^vue-loader',
}
GROUPS = {k:re.compile(v) for k,v in GROUPS.items()}

def direction(pkg):
    return next((k for k,v in GROUPS.items() if v.search(pkg)),None)

def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None

def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args])

def direct(m):
    return {k:str(v) for s in SECTIONS for k,v in m.get(s,{}).items() if isinstance(v,str)}

def read_yarn(lock):
    # Match standard npm descriptors only. Patches, URLs, aliases and protocol
    # remaps are outside this corpus. Skip selectors with ambiguous resolutions.
    classic = '# yarn lockfile v1' in lock[:500]
    if not classic and '\n__metadata:' not in lock[:500]:
        return None,{}
    result = {}
    for text, version in re.findall(r'^([^ \n#][^\n]*):\n  version:? "?([\d.]+)"?\r?$',lock,re.MULTILINE):
        if not VERSION.fullmatch(version):
            continue
        for key in text.split(', '):
            key = key.strip('"')
            if key in result and result[key] != version:
                result[key] = None
            else:
                result[key] = version
    return classic,result

def read_pnpm(lock):
    # pnpm 12 can store a separate package-manager lock document first.
    header = lock.split('\n---\n')[-1].split('\npackages:\n',1)[0]
    parser = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)
    if '\nimporters:\n' not in header:
        parsed = yaml.load(header, Loader=parser)
        return parsed.get('importers', {'.': parsed})
    # Only parse the requested manifest's importer. Ignore other workspace
    # packages when resolving a direct dependency for that manifest.
    class Importers:
        def get(self, path, default):
            for key in (path, "'" + path + "'", '"' + path + '"'):
                needle='\n  '+key+':\n'
                index=header.find(needle, header.find('\nimporters:\n'))
                if index<0:
                    continue
                block=header[index+len(needle):]
                boundary=re.search(r'\n {0,2}[^ \n]',block)
                if boundary:
                    block=block[:boundary.start()]
                return yaml.load(block, Loader=parser) or {}
            return default
    return Importers()

def resolve(profile,man,parsed,path):
    out = {}
    dep = direct(man)
    if profile=='npm':
        if path!='package.json':
            return {}
        declarations = direct(parsed.get('',{}))
        for k,v in dep.items():
            if declarations.get(k) != v:
                continue
            item = parsed.get('node_modules/'+k,{})
            if item.get('name',k)==k and not item.get('link') and item.get('integrity'):
                out[k] = item.get('version')
    elif profile=='pnpm':
        importer = parsed.get(str(Path(path).parent),{})
        for section in SECTIONS:
            for name,ref in importer.get(section,{}).items():
                if name not in dep or not isinstance(ref,dict) or str(ref.get('specifier'))!=dep[name]:
                    continue
                out[name] = str(ref.get('version')).split('(')[0]
    else:
        prefix = '@' if profile=='yarn-classic' else '@npm:'
        for name,selector in dep.items():
            if re.match(r'^[~^=v\d*<>]',selector):
                out[name] = parsed.get(name+prefix+selector)
    return {k:v for k,v in out.items() if isinstance(v,str) and VERSION.fullmatch(v)}

def value(v):
    return tuple(int(i) for i in v.split('.'))

class Source:
    def __init__(self,directory,repo):
        self.repo=repo
        self.path=directory/repo.replace('/','--')
        self.cat=subprocess.Popen(['git','-C',str(self.path),'cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    def close(self):
        self.cat.stdin.close()
        self.cat.wait()
    def read(self,rev,path):
        self.cat.stdin.write(f'{rev}:{path}\n'.encode())
        self.cat.stdin.flush()
        header=self.cat.stdout.readline()
        if header.endswith(b' missing\n'):
            return None
        size=int(header.split()[-1])
        data=self.cat.stdout.read(size)
        if self.cat.stdout.read(1)!=b'\n':
            raise ValueError('truncated git object')
        return data
    def snapshot(self,rev,lock):
        root,raw=self.read(rev,'package.json'),self.read(rev,lock)
        if not root or not raw:
            return None
        m=json.loads(root)
        manager=m.get('packageManager','')
        if not isinstance(manager,str):
            return None
        manager=manager.partition('+')[0]
        version=manager.partition('@')[2]
        mode='lock'
        cfg=None
        if lock=='package-lock.json':
            profile='npm'
            parsed=json.loads(raw).get('packages',{})
        elif lock=='pnpm-lock.yaml':
            profile='pnpm'
            parsed=read_pnpm(raw.decode())
        else:
            classic,parsed=read_yarn(raw.decode())
            if classic is None:
                return None
            if classic:
                profile='yarn-classic'
                if version and not version.startswith('1.'):
                    return None
            else:
                cfg=self.read(rev,'.yarnrc.yml')
                config=(yaml.safe_load(cfg) if cfg else {}) or {}
                mode='nodeLinker' if 'nodeLinker' in config else 'berry-default'
                linker=config.get('nodeLinker','pnp')
                profile={'pnp':'yarn-pnp','node-modules':'yarn-berry'}.get(linker)
                if not profile or version.startswith('1.'):
                    return None
        if manager and manager.partition('@')[0]!=profile.partition('-')[0]:
            return None
        return {'sha':rev,'rawLock':digest(raw),'root':root,'rootJson':m,'profile':profile,
                'mode':mode,'config':digest(cfg),'version':version if VERSION.fullmatch(version) else None,
                'index':parsed}
    def extract(self,base,head,lock,manifest):
        a,b=base['sha'],head['sha']
        origin=base['root'] if manifest=='package.json' else self.read(a,manifest)
        target=head['root'] if manifest=='package.json' else self.read(b,manifest)
        if not origin or not target or base['profile']!=head['profile']:
            return None
        old,new=json.loads(origin),json.loads(target)
        profile=head['profile']
        before=resolve(profile,old,base['index'],manifest)
        after=resolve(profile,new,head['index'],manifest)
        intersection=sorted(before.keys() & after.keys())
        upgraded={k:[before[k],after[k]] for k in intersection if value(before[k])<value(after[k])}
        areas={k:direction(k) for k in upgraded if direction(k)}
        if not areas:
            return None
        kept={k:before[k] for k in intersection if before[k]==after[k] and direction(k) and
              (direction(k) in areas.values() or k in ('react','react-dom','typescript','vite','eslint','@types/node','vitest','webpack'))}
        scripts=head['rootJson'].get('scripts',{})
        checks=[s for s in ('typecheck','type-check','test:unit','test:ci','test','lint','build','build-storybook','test:types') if s in scripts]
        return {'id':'train-'+b[:16],'project':self.repo,'base':a,'head':b,'profile':profile,
                'profileEvidence':head['mode'],'managerVersion':head['version'],'baseManagerVersion':base['version'],
                'nodeRange':head['rootJson'].get('engines',{}).get('node'),'manifest':manifest,'lock':lock,
                'changes':upgraded,'directions':areas,'retained':kept,
                'sha256':{'baseRoot':digest(base['root']),'headRoot':digest(head['root']),
                  'baseManifest':digest(origin),'headManifest':digest(target),'baseLock':base['rawLock'],'headLock':head['rawLock'],
                  'baseYarnConfig':base['config'],'headYarnConfig':head['config']},
                'expected':{'kind':'locked-upgrade','checks':checks,'primary':next(iter(areas)),
                            'assert':'direct resolutions equal all before and after versions in changes; retained direct versions stay fixed',
                            'install':'UNKNOWN','behavior':'UNKNOWN'}}
    def candidates(self,ref):
        for lock in LOCKS:
            if not self.read(ref,lock):
                continue
            history=git(self.path,'log','--first-parent','-n','52','--format=%H %P',ref,'--',lock).decode().splitlines()
            for line in history:
                refs=line.split()
                if len(refs)<2:
                    continue
                h,a=refs[:2]
                try:
                    base=self.snapshot(a,lock)
                    head=self.snapshot(h,lock)
                    if not base or not head or base['rawLock']==head['rawLock']:
                        continue
                    paths=['package.json']
                    if lock!='package-lock.json':
                        names=git(self.path,'diff','--name-only',a,h,'--','*/package.json').decode().splitlines()
                        paths.extend(p for p in names if re.fullmatch(r'[\w@./-]+/package.json',p))
                    result=[]
                    for p in paths[:32]:
                        row=self.extract(base,head,lock,p)
                        if row:
                            result.append(row)
                    if result:
                        yield max(result,key=rank)
                except (ValueError,TypeError,AttributeError,yaml.YAMLError):
                    continue
            break

def rank(row):
    changed=set(row['directions'].values())
    return (len(changed & {'storybook','pwa','routing','react','css','typescript'}),
            int(len(row['changes'])>=2),len(changed),len(row['directions']),-len(row['changes']))

def collect(job):
    directory,repo,ref=job
    src=Source(directory,repo)
    try:
        rows=[]
        for r in src.candidates(ref):
            rows.append(r)
            if len(rows)>=14:
                break
        # Prefer joint migrations across the requested areas. No evaluation
        # answers or prior card matches are consulted in this selection.
        selected=sorted(rows,key=rank,reverse=True)[:8]
        print(repo,len(selected),sum(len(r['changes'])>1 for r in selected),flush=True,file=sys.stderr)
        return selected
    finally:
        src.close()

def canonical(rows):
    return ''.join(json.dumps(r,sort_keys=True,separators=(',',':'))+'\n' for r in rows)

def verify(directory,rows,fetch):
    grouped=collections.defaultdict(list)
    for row in rows:
        grouped[row['project']].append(row)
    for repo,group in grouped.items():
        if not re.fullmatch(r'[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+',repo) or repo.endswith('/..'):
            raise ValueError(repo)
        path=directory/repo.replace('/','--')
        if fetch:
            if not path.exists():
                subprocess.run(['git','init','--bare','-q',str(path)],check=True)
            shas=[r['head'] for r in group]
            if not all(re.fullmatch('[0-9a-f]{40}',sha) for sha in shas):
                raise ValueError(repo)
            git(path,'fetch','--no-tags','--depth=2','https://github.com/'+repo+'.git',*shas)
        source=Source(directory,repo)
        try:
            for row in group:
                if not all(re.fullmatch('[0-9a-f]{40}',row[k]) for k in ('base','head')):
                    raise ValueError(repo)
                if row['lock'] not in LOCKS or not re.fullmatch('[A-Za-z0-9@._/-]+',row['manifest']):
                    raise ValueError(repo)
                parent=git(path,'cat-file','-p',row['head']).split(b'\n',2)[1].decode()
                if parent!='parent '+row['base']:
                    raise ValueError('not first parent '+row['id'])
                a,b=[source.snapshot(row[k],row['lock']) for k in ('base','head')]
                if source.extract(a,b,row['lock'],row['manifest'])!=row:
                    raise ValueError('training row mismatch: '+row['id'])
        finally:
            source.close()
    print('Verified manifest/lock evidence:',len(rows),'commits in',len(grouped),'repositories.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['collect','verify'])
    p.add_argument('--sources',type=Path,default=ROOT/'sources')
    p.add_argument('--fetch',action='store_true',help='fetch pinned public revisions for verification')
    p.add_argument('--file',type=Path,default=ROOT/'training.jsonl')
    args=p.parse_args()
    if args.mode=='collect':
        jobs=[(args.sources,repo,sha) for repo,sha in sorted(json.loads((ROOT/'training-heads.json').read_text()).items())]
        with concurrent.futures.ProcessPoolExecutor(4) as pool:
            rows=[r for group in pool.map(collect,jobs) for r in group]
        args.file.write_bytes(canonical(rows).encode())
    else:
        rows=[json.loads(line) for line in args.file.read_text().splitlines()]
        if len(set(r['head'] for r in rows))!=len(rows) or len(set(r['id'] for r in rows))!=len(rows):
            raise ValueError('duplicate case')
        verify(args.sources,rows,args.fetch)
if __name__=='__main__':
    main()
