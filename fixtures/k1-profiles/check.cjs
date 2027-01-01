'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createRequire} = require('node:module');
const {manifest,managers,versions} = require('./matrix.cjs');

function diagnostics(ts, root, source, strict) {
  const name = path.join(root,'probe.ts');
  fs.writeFileSync(name,source,{flag:'wx'});
  try {
    const options = {module:ts.ModuleKind.ESNext, moduleResolution:ts.ModuleResolutionKind.Bundler,
      target:ts.ScriptTarget.ES2022, strict, noEmit:true, types:[]};
    return ts.getPreEmitDiagnostics(ts.createProgram([name],options)).map(d=>d.code);
  } finally { fs.unlinkSync(name); }
}

async function axiosChecks(load, root, modern) {
  const axios = load('axios'), ts = load('typescript');
  const results = [];
  for (const strict of [true,false]) {
    const check = change => diagnostics(ts,root,
      "import axios from 'axios'; axios.interceptors.request.use(config=>{"+change+";return config})",strict);
    const replace = check("config.headers={'X-Key':'probe'}");
    assert.deepEqual(replace,modern?[2322]:[]);
    const preserve = check(modern ? "config.headers.set('X-Key','probe')" :
      "config.headers={...config.headers,'X-Key':'probe'}");
    assert.deepEqual(preserve,[]);
    results.push({strict,replace,preserve});
  }
  for (const replace of [false,true]) {
    let headers;
    const client = axios.create({adapter:async config=>{
      headers=config.headers;
      return {data:'ok',status:200,statusText:'OK',headers:{},config};
    }});
    client.interceptors.request.use(config=>{
      if (replace) config.headers={'X-Key':'probe'};
      else if (modern) config.headers.set('X-Key','probe');
      else config.headers={...config.headers,'X-Key':'probe'};
      return config;
    });
    await client.get('/local',{headers:{'X-Caller':'kept'}});
    assert.equal(headers['X-Key'],'probe');
    assert.equal(headers['X-Caller'],replace?undefined:'kept');
  }
  return {typecheck:results,callerHeaderLostOnReplacement:true,callerHeaderRetainedOnUpdate:true};
}

async function queryChecks(load, modern) {
  const {createElement:h}=load('react');
  const {renderToString}=load('react-dom/server');
  const {QueryClient,QueryClientProvider,useQuery}=load('@tanstack/react-query');
  const key=['test','region'],fn=async()=>'north';
  // Isolate each form. A cache hit must not rescue a missing query function.
  for (const positional of [true,false]) {
    const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
    const options={initialData:'initial',enabled:false};
    function Example(){
      const r=positional?useQuery(key,fn,options):useQuery({queryKey:key,queryFn:fn,...options});
      return h('output',null,r.data);
    }
    const render=()=>renderToString(h(QueryClientProvider,{client},h(Example)));
    try {
      if(positional && modern) assert.throws(render,/Bad argument type|only the "Object" form/);
      else assert.equal(render(),'<output>initial</output>');
      client.clear();
      if(positional && modern) await assert.rejects(client.fetchQuery(key,fn),/Missing queryFn/);
      else {
        const answer=await (positional?client.fetchQuery(key,fn):client.fetchQuery({queryKey:key,queryFn:fn}));
        assert.equal(answer,'north');
        assert.equal(client.getQueryData(key),'north');
        assert.equal(client.getQueryData(['wrong']),undefined);
      }
    } finally {client.clear();}
  }
  return {ssr:'disabled-initial-data',positional:modern?'hook-error-and-missing-queryFn':'ok',object:'ok'};
}

async function browserChecks(load, modern, executablePath) {
  const browser=await load('@playwright/test').chromium.launch({executablePath,headless:true});
  try {
    const page=await browser.newPage();
    await page.setContent('<button>Outside</button><main><button>Save</button></main>');
    if(modern) {
      assert.equal(page.accessibility,undefined);
      assert.throws(()=>page.accessibility.snapshot(),TypeError);
    } else {
      const tree=await page.accessibility.snapshot();
      assert.match(JSON.stringify(tree),/"name":"Save"/);
    }
    const yaml=await page.locator('main').ariaSnapshot();
    assert.match(yaml,/button "Save"/);
    assert.doesNotMatch(yaml,/Outside/);
    return {chromium:browser.version(),accessibility:modern?'removed':'snapshot',scopedAria:'ok'};
  } finally {await browser.close();}
}

async function main(){
  const [location,manager,arm,chromium]=process.argv.slice(2);
  assert.ok(Object.hasOwn(versions,arm) && Object.hasOwn(managers,manager));
  assert.equal(process.env.NODE_ENV,'development');
  const root=path.resolve(location,manager,arm), load=createRequire(path.join(root,'package.json'));
  const lock=managers[manager][1];
  assert.deepEqual(fs.readFileSync(path.join(root,lock)),fs.readFileSync(path.join(__dirname,'locks',manager,arm,lock)));
  const deps=manifest(arm).dependencies;
  // Bind the primary transition separately from the neighboring controls.
  assert.deepEqual(versions.base,['4.36.1','0.23.0','1.56.1']);
  assert.deepEqual(versions.target,['5.75.5','1.21.0','1.57.0']);
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(root,'package.json'))),manifest(arm));
  for (const [name,version] of Object.entries(deps)) {
    const folder=fs.realpathSync(path.join(root,'node_modules',name));
    const pkg=JSON.parse(fs.readFileSync(path.join(folder,'package.json')));
    assert.equal(pkg.name,name);
    assert.equal(pkg.version,version,name);
    assert.ok(fs.realpathSync(load.resolve(name)).startsWith(folder+path.sep));
  }
  const modern=arm==='target'||arm==='nearby';
  const query=await queryChecks(load,modern);
  const playwright=await browserChecks(load,modern,chromium);
  const axios=await axiosChecks(load,root,modern);
  console.log(JSON.stringify({manager,arm,deps,query,axios,playwright}));
}
main().catch(e=>{console.error(e);process.exitCode=1;});
