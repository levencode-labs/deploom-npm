'use strict';
// Both arms use their own immutable lock, module resolution and package pins.
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const {join} = require('node:path');
const {existsSync} = require('node:fs');

const setup = {
  "profile": "npm",
  "manager": "npm@11.21.3",
  "changes": {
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
    ],
    "@types/node": [
      "26.6.6",
      "26.6.11"
    ]
  },
  "retained": {
    "typescript": "6.0.3"
  }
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
  const codec = require('@recipient/codec');
  const location = require.resolve('@recipient/codec');
  assert.equal(fs.realpathSync(location), fs.realpathSync('packages/codec/index.cjs'));
  assert.equal(codec('hello'), 'aGVsbG8');
  const codecRequire = require('node:module').createRequire(location);
  assert.equal(codecRequire('@types/node/package.json').version, expected['@types/node']);
  checks.push('workspace-codec-link-and-types-provider');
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
