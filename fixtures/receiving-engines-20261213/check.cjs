'use strict'
const assert = require('node:assert/strict')
const { createHash } = require('node:crypto')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { observations } = require('./observations.json')
const evidence = require('./evidence.json')

const eslint9 = ['^12.22.0 || ^14.17.0 || >=16.0.0', '^18.18.0 || ^20.9.0 || >=21.1.0']
const cases = {
  'eslint|8.57.0|9.32.0': ['npm', ...eslint9],
  'eslint|8.57.1|9.32.0': ['npm', ...eslint9],
  'eslint|9.28.0|10.0.2': ['pnpm', eslint9[1], '^20.19.0 || ^22.13.0 || >=24'],
  '@babel/core|7.29.6|8.0.6': ['npm', '>=6.9.0', '^22.18.0 || >=24.11.0'],
}

function verify(row, target) {
  const key = [row.package, row.from, row.to].join('|')
  const [manager, beforeNode, afterNode] = cases[key]
  assert.equal(row.profile, manager)
  assert.notEqual(beforeNode, afterNode)
  assert.equal(row.base.release.node, beforeNode)
  assert.equal(row.base.lock.node, beforeNode)
  assert.equal(target.release.node, afterNode)
  assert.equal(target.lock.node, afterNode)
  for (const [arm, version] of [[row.base, row.from], [target, row.to]]) {
    assert.equal(arm.release.package, row.package)
    assert.equal(arm.release.version, version)
    assert.equal(arm.lock.version, version)
    assert.match(arm.lock.integrity, /^sha512-[A-Za-z0-9+/=]+$/)
  }
  if (row.package === '@babel/core') {
    assert.deepEqual(row.base.lock.preset, { version: '7.29.2', corePeer: '^7.0.0-0' })
    assert.deepEqual(target.lock.preset, { version: '8.0.6', corePeer: '^8.0.0' })
  }
}

assert.deepEqual(observations.map(row => [row.package, row.from, row.to].join('|')).sort(), Object.keys(cases).sort())
assert.equal(evidence.fixtureSha256, createHash('sha256').update(readFileSync(join(__dirname, 'check.cjs'))).digest('hex'))
for (const row of observations) {
  const { package: name, from, to, target } = row
  verify(row, target)
  assert.throws(() => verify(row, { ...target, lock: row.base.lock }))
  assert.throws(() => verify(row, { ...target, release: row.base.release }))
  assert.ok(evidence.claims.some(claim =>
    claim.package === name && claim.from === from && claim.to === to && claim.check === 'test' && claim.outcome === 'passed'))
}
assert.equal(evidence.claims.length, observations.length)
console.log(`Checked ${observations.length} source/lock engine transitions and ${observations.length * 2} mismatches.`)
