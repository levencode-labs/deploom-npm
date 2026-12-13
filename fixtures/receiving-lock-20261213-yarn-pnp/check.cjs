'use strict';
// Both arms use their own immutable lock, module resolution and package pins.
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const {join} = require('node:path');
const {existsSync} = require('node:fs');

const setup = {
  "profile": "yarn-pnp",
  "manager": "yarn@4.12.0",
  "changes": {
    "react-router-dom": [
      "6.21.3",
      "6.22.0"
    ]
  },
  "retained": {
    "react": "18.2.0",
    "react-dom": "18.2.0"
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
  const {matchRoutes, createMemoryRouter} = require('react-router-dom');
  assert.equal(metadata['react-router-dom'].peerDependencies.react, '>=16.8');
  assert.equal(metadata['react-router-dom'].peerDependencies['react-dom'], '>=16.8');
  assert.equal(require('react').version, '18.2.0');
  assert.equal(require('react-dom').version, '18.2.0');
  const routes = [{path: '/users/:id', id:'user'}];
  assert.equal(matchRoutes(routes, '/unknown'), null);
  const router = createMemoryRouter(routes, {initialEntries: ['/users/7']});
  assert.equal(router.state.matches[0].params.id, '7');
  await router.navigate('/users/8?tab=bio');
  assert.equal(router.state.matches[0].params.id, '8');
  assert.equal(router.state.location.search, '?tab=bio');
  router.dispose();
  assert.throws(() => require('react-router'), /isn't declared|not declared|Cannot find module/);
  checks.push('router-memory-navigation-and-pnp-boundary');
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
