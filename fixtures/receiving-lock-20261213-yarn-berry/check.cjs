'use strict';
// Both arms use their own immutable lock, module resolution and package pins.
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const {join} = require('node:path');
const {existsSync} = require('node:fs');

const setup = {
  "profile": "yarn-berry",
  "manager": "yarn@4.12.0",
  "changes": {
    "react": [
      "19.3.0",
      "19.3.1"
    ],
    "react-dom": [
      "19.3.0",
      "19.3.1"
    ],
    "storybook": [
      "10.6.0",
      "10.6.3"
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
  const {expect, fn} = await import('storybook/test');
  const submit = fn();
  await expect(submit).not.toHaveBeenCalled();
  submit({id:7});
  await expect(submit).toHaveBeenCalledWith({id:7});
  await expect(submit).toHaveBeenCalledTimes(1);
  checks.push('storybook-test-mock-interaction');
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
