'use strict';
// Both arms use their own immutable lock, module resolution and package pins.
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const {join} = require('node:path');
const {existsSync} = require('node:fs');

const setup = {
  "profile": "pnpm",
  "manager": "pnpm@10.26.1",
  "changes": {
    "vite": [
      "6.1.0",
      "6.2.0"
    ],
    "vitest": [
      "3.0.5",
      "3.0.7"
    ],
    "workbox-window": [
      "7.4.0",
      "7.4.1"
    ],
    "eslint": [
      "10.14.0",
      "10.15.0"
    ],
    "@types/node": [
      "26.6.6",
      "26.6.11"
    ],
    "typescript": [
      "5.9.3",
      "6.0.3"
    ],
    "react": [
      "19.3.0",
      "19.3.1"
    ],
    "react-dom": [
      "19.3.0",
      "19.3.1"
    ],
    "postcss": [
      "8.5.33",
      "8.5.34"
    ]
  },
  "retained": {}
};
async function probe(profile, expected) {
  const assert = require('node:assert/strict');
  const fs = require('node:fs');
  const path = require('node:path');
  const {spawnSync} = require('node:child_process');
  const pins = require('./package.json').dependencies;
  assert.deepEqual(pins, expected);
  const pnp = profile === 'yarn-pnp';
  assert.equal(Boolean(process.versions.pnp), pnp);
  assert.equal(fs.existsSync('node_modules'), !pnp);
  const metadata = {};
  for (const name of Object.keys(expected)) {
    const file = pnp
      ? require('pnpapi').resolveToUnqualified(name + '/package.json', process.cwd() + '/')
      : path.resolve('node_modules', name, 'package.json');
    metadata[name] = JSON.parse(fs.readFileSync(file, 'utf8'));
    assert.equal(metadata[name].name, name);
  }
  const versions = Object.fromEntries(Object.entries(metadata).map(([k,v]) => [k, v.version]));
  function verifyVersions(observed) {
    for (const name of Object.keys(expected)) {
      assert.ok(Object.hasOwn(observed, name), 'missing dependency ' + name);
      assert.equal(observed[name], expected[name], 'version mismatch ' + name);
    }
  }
  verifyVersions(versions);
  for (const name of Object.keys(expected)) {
    const wrongVersion = {...versions, [name]: '0.0.0-invalid'};
    const missing = {...versions};
    delete missing[name];
    assert.throws(() => verifyVersions(wrongVersion), /version mismatch/);
    assert.throws(() => verifyVersions(missing), /missing dependency/);
  }
  const checks = [];
  const react = require('react');
  const renderer = require('react-dom');
  const {renderToStaticMarkup} = require('react-dom/server');
  assert.equal(renderer.version, react.version);
  assert.equal(metadata['react-dom'].peerDependencies.react, '^' + react.version);
  const html = renderToStaticMarkup(react.createElement('button', {type: 'button'}, 'Save & exit'));
  assert.equal(html, '<button type="button">Save &amp; exit</button>');
  checks.push('react-dom-peer-and-ssr');
  const postcss = require('postcss');
  const result = await postcss([{
    postcssPlugin: 'receiver-color',
    Declaration: {color(decl) { if (decl.value === 'red') decl.value = '#f00'; }},
  }]).process('.hero{color:red;margin:0}', {from: undefined});
  assert.equal(result.css, '.hero{color:#f00;margin:0}');
  assert.throws(() => postcss.parse('.hero{color:red'), /Unclosed block/);
  checks.push('postcss-transform-and-invalid-block');
  const ts = require('typescript');
  const file = path.resolve('node-contract.ts');
  function diagnostics(type) {
    const source = 'import {Buffer} from "node:buffer";\nexport const sample: ' + type + ' = Buffer.from("ok").toString("hex");';
    const options = {noEmit: true, strict: true, types: ['node'], target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.Node16, moduleResolution: ts.ModuleResolutionKind.Node16};
    const host = ts.createCompilerHost(options);
    const original = host.getSourceFile.bind(host);
    host.getSourceFile = (name, lang, ...rest) => name === file
      ? ts.createSourceFile(file, source, lang)
      : original(name, lang, ...rest);
    const program = ts.createProgram([file], options, host);
    return ts.getPreEmitDiagnostics(program).map(d => d.code);
  }
  assert.deepEqual(diagnostics('string'), []);
  assert.deepEqual(diagnostics('number'), [2322]);
  checks.push('node-buffer-typecheck-and-TS2322');
  const {Linter} = require('eslint');
  const lint = text => new Linter().verify(text, {rules: {'no-undef': 'error'}}).map(m => m.ruleId);
  assert.deepEqual(lint('const x = 1; void x;'), []);
  assert.deepEqual(lint('void missing;'), ['no-undef']);
  checks.push('eslint-flat-no-undef');
  const {build} = await import('vite');
  const entry = 'receiver-source.mjs';
  fs.writeFileSync(entry, 'export const label = "receiver-ready";', {flag:'wx'});
  let bundle;
  try {
    bundle = await build({configFile: false, logLevel: 'silent',
      build: {write: false, minify: false, lib: {entry, formats: ['es'], fileName: 'receiver'}}});
  } finally { fs.unlinkSync(entry); }
  const chunk = [bundle].flat().flatMap(x => x.output).find(x => x.type === 'chunk');
  assert.ok(chunk && chunk.exports.includes('label'));
  assert.match(chunk.code, /receiver-ready/);
  checks.push('vite-build-in-memory-es-module');
  const test = 'receiver.test.mjs';
  fs.writeFileSync(test, "import {it, expect} from 'vitest'; it('normalizes a path', () => expect(new URL('/a/../b','https://example.org').pathname).toBe('/b'));", {flag:'wx'});
  try {
    const run = spawnSync(process.execPath, ['node_modules/vitest/vitest.mjs','run',test,'--maxWorkers=1','--minWorkers=1','--reporter=json'],
      {encoding:'utf8', timeout:60000, env:{...process.env, CI:'true'}});
    if (run.error) throw run.error;
    assert.equal(run.status, 0, run.stderr + run.stdout);
    const report = JSON.parse(run.stdout);
    assert.equal(report.numPassedTests, 1);
    assert.equal(report.numFailedTests, 0);
  } finally { fs.unlinkSync(test); }
  checks.push('vitest-path-assertion');
  const {messageSW} = require('workbox-window');
  const mock = {postMessage(data, ports) {
    assert.deepEqual(data, {action:'GET_VERSION'});
    assert.equal(ports.length, 1);
    ports[0].postMessage({version: 3});
    ports[0].close();
  }};
  assert.deepEqual(await messageSW(mock, {action:'GET_VERSION'}), {version:3});
  checks.push('workbox-message-channel-mock');
  const peers = Object.fromEntries(Object.entries(metadata)
    .filter(([,v]) => v.peerDependencies)
    .map(([k,v]) => [k, v.peerDependencies]));
  console.log(JSON.stringify({versions, peers, checks, rejectedVersionControls:Object.keys(expected).length*2}));
}

for (const [index, arm] of ['before','after'].entries()) {
  const cwd = join(__dirname, arm);
  const pins = Object.fromEntries(Object.entries(setup.changes).map(([name,pair]) => [name,pair[index]]));
  const expected = {...pins, ...setup.retained};
  const program = '(' + probe.toString() + ')(' + JSON.stringify(setup.profile) + ',' + JSON.stringify(expected) +
    ').catch(e => {console.error(e); process.exitCode = 1;});';
  const args = setup.profile === 'yarn-pnp' ? ['--require','./.pnp.cjs'] : [];
  const result = spawnSync(process.execPath, [...args,'--input-type=commonjs','-e',program],
    {cwd, timeout:240000, encoding:'utf8'});
  if (result.error) throw result.error;
  assert.equal(result.status, 0, arm + ': ' + result.stderr + result.stdout);
  console.log(JSON.stringify({arm, ...JSON.parse(result.stdout)}));
}
