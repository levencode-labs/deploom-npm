'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {readFileSync} = require('node:fs');
const {createHash} = require('node:crypto');
const {manifest} = require('../fixtures/k1-profiles/matrix.cjs');
const fixtures = path.resolve(__dirname, '../fixtures');

for (const name of ['k1-profiles', 'vite8-vue-peer']) {
  test(name + ' retains both sides of each claim and its exact checker', () => {
    const read = file => readFileSync(path.join(fixtures, name, file));
    const {fixtureSha256, claims} = JSON.parse(read('evidence.json'));
    const bytes = read('check.cjs');
    assert.equal(createHash('sha256').update(bytes).digest('hex'), fixtureSha256);
    const [before, after] = name === 'k1-profiles'
      ? ['base', 'target'].map(manifest)
      : ['before', 'after'].map(arm => JSON.parse(read(arm + '/package.json')));
    const changed = Object.keys(before.dependencies)
      .filter(pkg => before.dependencies[pkg] !== after.dependencies[pkg]);
    assert.deepEqual(claims.map(c => c.package).sort(), changed.sort());
    for (const claim of claims) {
      assert.equal(claim.from, before.dependencies[claim.package]);
      assert.equal(claim.to, after.dependencies[claim.package]);
      for (const value of [claim.package, claim.from, claim.to]) assert.ok(bytes.includes(value));
    }
  });
}
