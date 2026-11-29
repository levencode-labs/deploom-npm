'use strict';
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const pnpm = path.resolve(process.argv[2]);
const out = path.resolve(process.argv[3]);
fs.mkdirSync(out);
const donor = path.join(__dirname, '..', 'ts6-tsup-dts');
const hash = data => createHash('sha256').update(data).digest('hex');
function run(args, cwd) {
  const result = spawnSync(process.execPath, args, { cwd, encoding: 'utf8', timeout: 180_000 });
  if (result.error) throw result.error;
  assert.equal(typeof result.status, 'number');
  return { code: result.status, output: result.stdout + result.stderr };
}
function write(root, file, data) {
  const target = path.join(root, file);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.writeFileSync(target, data);
}
function referenceProject(root, legacy) {
  write(root, 'solution.json', JSON.stringify({ files: [], references: [{ path: './consumer' }] }));
  for (const name of ['lib', 'consumer']) {
    const compilerOptions = { composite: true, declaration: true, rootDir: 'src', outDir: 'dist',
      module: 'ESNext', target: 'ES2020', moduleResolution: legacy ? 'node' : 'bundler' };
    if (legacy) compilerOptions.baseUrl = './';
    write(root, name + '/tsconfig.json', JSON.stringify({ compilerOptions, include: ['src/**/*.ts'],
      references: name === 'consumer' ? [{ path: '../lib' }] : [] }));
  }
  write(root, 'lib/src/api.ts', 'export type Point = { x: number };\nexport const point = (x: number): Point => ({x});\n');
  write(root, 'consumer/src/use.ts', "import {point, type Point} from '../../lib/src/api';\nexport const answer: Point = point(42);\n");
}
const receipts = {};
for (const [phase, tool, legacy, version] of [
  ['baseline', 'baseline', true, '5.9.2'], ['held', 'target', true, '6.0.3'], ['repair', 'patched', false, '6.0.3'],
]) {
  const root = path.join(out, phase);
  fs.cpSync(path.join(donor, tool), root, {recursive:true, filter:file => path.basename(file) !== 'node_modules'});
  assert.equal(run([pnpm, '--version'], root).output.trim(), '10.12.1');
  const install = run([pnpm, 'install', '--frozen-lockfile', '--ignore-scripts', '--config.registry=https://registry.npmjs.org/'], root);
  assert.equal(install.code, 0, install.output);
  const ts = path.join(root, 'node_modules', 'typescript');
  assert.equal(require(path.join(ts, 'package.json')).version, version);
  referenceProject(root, legacy);
  const args = [path.join(ts, 'bin', 'tsc'), '--build', 'solution.json', '--pretty', 'false'];
  const first = run(args, root);
  const diagnostics = [...new Set(first.output.match(/TS\d+/g) || [])].sort();
  const receipt = { compiler:version, node:process.version, pnpm:'10.12.1', install:install.code,
    compilerExit:first.code, diagnostics, lockSha256:hash(fs.readFileSync(path.join(root, 'pnpm-lock.yaml'))) };
  if (phase === 'held') {
    assert.notEqual(first.code, 0, first.output);
    assert(diagnostics.includes('TS5101') && diagnostics.includes('TS5107'), first.output);
  } else {
    assert.equal(first.code, 0, first.output);
    const declarations = {};
    for (const file of ['lib/dist/api.d.ts', 'consumer/dist/use.d.ts']) {
      const bytes = fs.readFileSync(path.join(root, file));
      assert.match(bytes.toString('utf8'), /Point/);
      declarations[file] = hash(bytes);
    }
    receipt.declarations = declarations;
    assert.equal(run(args, root).code, 0, 'incremental project build failed');
    if (phase === 'repair') assert.deepEqual(declarations, receipts.baseline.declarations);
  }
  receipts[phase] = receipt;
  const report = path.join(out, phase + '.json');
  fs.writeFileSync(report, JSON.stringify(receipt, null, 2) + '\n', { flag:'wx' });
}
console.log(JSON.stringify(receipts));
