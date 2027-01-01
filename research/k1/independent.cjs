'use strict';
// Pinned public files are parsed as strings only. Never import these files.
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const {manifest}=require('./matrix.cjs');
const {inspect}=require('./conditions.cjs');
const ts=require(path.resolve(process.argv[2],'npm/target/node_modules/typescript'));
const samples=[
  ['@tanstack/react-query','docmost/docmost/494806348576d76b117d13f21e60fd3751cb9896/apps/client/src/features/favorite/queries/favorite-query.ts',
    '2abcd232fa524ec342b1893c21cd411e0179ba6155316ce8abee529be2fa1b2c',
    'const { data } = useQuery({',"useQuery(['fixture'], queryFn); const { data } = useQuery({"],
  ['axios','PanJiaChen/vue-element-admin/0caa975ee224074c77540107b1fe076081cdf306/src/utils/request.js',
    '5abe23ca5e3028c54cf1c7d7e4045f7f7df97397609f65a0e75036c8b7843a0e',
    "config.headers['X-Token'] = getToken()", "config.headers = {'X-Token':getToken()}"],
  ['@playwright/test','react-dropzone/react-dropzone/22d0f34e48407ce9512060740c524e5419eea262/e2e/docs-smoke.e2e.ts',
    '936a9843bac3832fd7c6b137405f27bf7de0210740ce852648864a526fd1716f',
    'await page.goto(route,','await page.accessibility.snapshot(); await page.goto(route,'],
];
for(const [name,source,digest,needle,replacement] of samples) {
  const text=fs.readFileSync(path.join(process.argv[3],path.basename(source)),'utf8');
  assert.equal(createHash('sha256').update(text).digest('hex'),digest,source);
  // Counterfactual context, not a claim about the upstream dependency graph.
  const context={package:name,from:manifest('base').dependencies[name],to:manifest('target').dependencies[name],
    manager:'npm',managerVersion:'11.16.0',aliases:false};
  assert.equal(inspect(ts,context,text).reason,'NO_BOUND_SITE');
  assert.equal(text.split(needle).length,2);
  const modified=inspect(ts,context,text.replace(needle,replacement));
  assert.equal(modified.status,'REVIEW',name);
  assert.equal(modified.sites.length,1);
  console.log(source,'original: no bound site, seeded control:',modified.sites[0].signal);
}

// Separate search-selected sample. Exact syntax locations only, without
// changing the files or awarding credit against the frozen receiver rubric.
for (const sample of require('./public-sites.json')) {
  const name=sample.package;
  const bytes=fs.readFileSync(path.join(process.argv[3],sample.file));
  assert.equal(createHash('sha256').update(bytes).digest('hex'),sample.sha256);
  const result=inspect(ts,{package:name,from:manifest('base').dependencies[name],
    to:manifest('target').dependencies[name],manager:'npm',managerVersion:'11.16.0',aliases:false},bytes.toString());
  if (sample.lines.length) {
    assert.equal(result.status,'REVIEW');
    assert.equal(result.failureProven,false);
    assert.deepEqual(result.sites.map(s=>s.line),sample.lines);
  } else assert.equal(result.reason,'NO_BOUND_SITE');
  console.log(sample.file, result.status, sample.lines);
}
