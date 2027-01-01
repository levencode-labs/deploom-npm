'use strict';
const assert=require('node:assert/strict');
const path=require('node:path');
const {manifest,managers}=require('./matrix.cjs');
const {inspect}=require('./conditions.cjs');
const ts=require(path.resolve(process.argv[2],'npm/target/node_modules/typescript'));
const cases={
  '@tanstack/react-query':[
    "import {useQuery as q,QueryClient as Client} from '@tanstack/react-query'; const c=new Client();",
    "q(['a'],fn); c.fetchQuery(['a'],fn)",
    "q({queryKey:['a'],queryFn:fn}); c.fetchQuery({queryKey:['a'],queryFn:fn})",
    "function f(q,c){q(['a'],fn); c.fetchQuery(['a'],fn)}",
    2],
  axios:[
    "import http from 'axios';const api=http.create();",
    "api.interceptors.request.use(c=>{c.headers={x:'secret'};return c})",
    "api.interceptors.request.use(c=>{c.headers.set('x','secret');return c})",
    "api.interceptors.request.use(c=>{function f(c){c.headers={}};return c})",
    1],
  '@playwright/test':[
    "import {test as it} from '@playwright/test';",
    "it('x',async({page:p})=>await p.accessibility.snapshot())",
    "it('x',async({page:p})=>await p.locator('main').ariaSnapshot())",
    "it('x',async({page:p})=>{function f(p){p.accessibility.snapshot()}})",
    1],
};
const restCases={
  axios:"api.interceptors.request.use((...args)=>{args.headers={}})",
  '@playwright/test':"it('x',async(...{page:p})=>p.accessibility.snapshot())",
};
let refusals=0;
for(const [name,[header,risk,safe,shadow,count]] of Object.entries(cases)){
  for(const [manager,[managerVersion]] of Object.entries(managers)){
    const context={package:name,from:manifest('base').dependencies[name],to:manifest('target').dependencies[name],
      manager,managerVersion,aliases:false};
    const result=inspect(ts,context,header+risk);
    assert.equal(result.status,'REVIEW',name);
    assert.equal(result.sites.length,count);
    assert.equal(result.failureProven,false);
    assert.ok(!JSON.stringify(result).includes('secret'));
    const negatives=[header+safe,header+shadow,risk,'// '+risk,header+'(', 'x'.repeat(131073)];
    if(restCases[name]) negatives.push(header+restCases[name]);
    for(const text of negatives){
      assert.equal(inspect(ts,context,text).status,'UNKNOWN');
      refusals++;
    }
    for(const change of [{manager:[manager]},{aliases:true},{managerVersion:'unknown'},{manager:'berry'},
        {from:manifest('prior').dependencies[name]},{to:manifest('nearby').dependencies[name]}]){
      assert.equal(inspect(ts,{...context,...change},header+risk).status,'UNKNOWN');
      refusals++;
    }
  }
}
console.log('Nine positive samples and',refusals,'refusal controls passed');
