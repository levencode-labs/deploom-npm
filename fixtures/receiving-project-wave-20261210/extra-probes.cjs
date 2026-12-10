'use strict';
// Supplemental checks against an already executed receiving project, never a replacement cohort.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createRequire} = require('node:module');
const {spawnSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const local = createRequire(path.join(process.cwd(), 'package.json'));
const cid = process.argv[2];
const sha = file => createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const output = {case:cid, node:process.version, platform:process.platform, arch:process.arch, probes:[]};
function run(args, cwd = process.cwd()) {
  const result = spawnSync(process.execPath, args, {cwd, encoding:'utf8', timeout:120000});
  output.probes.push({command:['node', ...args], cwd:path.relative(process.cwd(), cwd)||'.', exitCode:result.status,
                     stdout:result.stdout, stderr:result.stderr});
  assert.equal(result.status, 0, result.stdout + result.stderr);
  return result.stdout;
}
(async () => {
  assert.equal(process.version, 'v24.22.3');
  if (cid === 'T01') {
    // This additional solution graph is explicit; neither config is an upstream-authored file.
    const build = {extends:'./tsconfig.prod.json',compilerOptions:{rootDir:'lib',outDir:'.wave-out',
                  composite:true,incremental:true,tsBuildInfoFile:'.wave.tsbuildinfo'}};
    const solution = {files:[],references:[{path:'./tsconfig.wave-lib.json'}]};
    output.probeConfigs = {build, solution};
    fs.writeFileSync('tsconfig.wave-lib.json', JSON.stringify(build));
    fs.writeFileSync('tsconfig.wave-solution.json', JSON.stringify(solution));
    const cmd = ['node_modules/typescript/bin/tsc','--build','tsconfig.wave-solution.json','--verbose'];
    run([...cmd, '--force']);
    const declared = sha('.wave-out/index.d.ts');
    const state = sha('.wave.tsbuildinfo');
    const again = run(cmd);
    assert.match(again, /up to date/i);
    assert.equal(sha('.wave-out/index.d.ts'), declared);
    assert.equal(sha('.wave.tsbuildinfo'), state);
    assert.equal(sha('dist/index.d.ts'), declared);
    output.declarationSha256 = declared;
    output.incrementalStateSha256 = state;
    output.compiler = local('typescript/package.json').version;
  } else if (cid === 'T02') {
    const dir = path.resolve('packages/plugin-react');
    const pkg = JSON.parse(fs.readFileSync(path.join(dir,'package.json')));
    assert.equal(pkg.exports, './dist/index.js');
    output.export = pkg.exports;
    output.declarationSha256 = sha(path.join(dir, 'dist/index.d.ts'));
    output.exportSha256 = sha(path.join(dir, pkg.exports));
    run(['--input-type=module','--eval',"import react from '@vitejs/plugin-react'; import assert from 'node:assert/strict'; assert.equal(typeof react, 'function'); assert(react().length > 0)"],dir);
  } else if (cid === 'D01') {
    const manifest = local('jsdom/package.json');
    output.jsdom = manifest.version;
    output.nodeRequirement = manifest.engines.node;
    output.matcherSourceSha256 = sha('tests/ssr.test.tsx');
    const source = fs.readFileSync('tests/ssr.test.tsx','utf8');
    assert.match(source, /toHaveTextContent/); assert.match(source, /toBeInTheDocument/);
    run(['node_modules/typescript/bin/tsc','--noEmit']);
  } else if (cid === 'E01') {
    const eslint = new (local('eslint').ESLint)();
    const found = await eslint.calculateConfigForFile('test/xor.display.ts');
    assert.equal(found.languageOptions.parserOptions.projectService, true);
    assert(Object.keys(found.rules).some(key => key.includes('expect-type')));
    assert.equal(await eslint.isPathIgnored('lib/index.ts'), true);
    output.typedRules = Object.keys(found.rules).filter(key => key.includes('expect-type'));
    output.unmatched = 'lib/index.ts';
  } else if (cid === 'E02') {
    const eslint = new (local('eslint').ESLint)();
    for (const ignored of ['examples/react/eslint.config.js','tests/fixtures/file.js','dist/esm/index.js']) {
      assert(await eslint.isPathIgnored(ignored), ignored);
      output.probes.push({ignored});
    }
    assert.equal(await eslint.isPathIgnored('src/index.js'),false);
    const configured = await eslint.calculateConfigForFile('src/index.js');
    assert('markdown' in configured.plugins); output.plugin = 'markdown';
  } else throw new Error('Unknown supplemental case');
  output.status='PASS';
})().catch(error=>{output.status='FAIL';output.error=String(error);process.exitCode=1;})
  .finally(()=>console.log(JSON.stringify(output,null,2)));
