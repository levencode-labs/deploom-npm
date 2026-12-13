'use strict'
// Both published package manifests were read from integrity-checked archives.
// The Git inputs retain selected fields. See replay.py for independent live checks.
const assert = require('node:assert/strict')
const {createHash} = require('node:crypto')
const {readFileSync} = require('node:fs')
const {join} = require('node:path')
const read = path => readFileSync(join(__dirname, path))
const sha = data => createHash('sha256').update(data).digest('hex')
const raw = read('contracts.json')
const training = read('../../knowledge/review/receiving-20261213/training.jsonl')
const {schema, trainingSha256, contracts, releases} = JSON.parse(raw)
const evidence = JSON.parse(read('evidence.json'))
assert.equal(schema, 1)
assert.equal(sha(raw), 'd48336a2552eb8663c911cdd7d94ee23d3df6ee1532d5fc0ade25bb69c0c9874')
assert.equal(sha(training), trainingSha256)
assert.equal(trainingSha256, '037131002e3dc6b6bf1ac1d308257675c7922a386b2b905dc2826cffe8dc15bb')
assert.equal(evidence.fixtureSha256, sha(read('check.cjs')))
const keys = `
@types/node|26.6.6|26.6.11
@types/node|26.6.5|26.6.6
@types/node|26.6.3|26.6.5
@types/node|26.1.2|26.2.0
@types/node|25.5.0|25.6.0
@types/node|26.6.11|26.6.12
@types/node|26.6.1|26.6.4
@types/node|26.2.0|26.6.3
@types/node|26.4.1|26.6.1
@types/node|25.3.3|26.5.0
@types/node|26.2.0|26.4.1
@types/node|26.0.1|26.1.1
@types/node|25.6.0|25.9.13
@types/node|25.9.3|25.9.5
@types/node|25.9.1|25.9.5
@types/node|25.9.2|25.9.4
@types/node|25.7.0|25.9.1
@types/node|25.6.0|25.7.0
@types/node|22.15.31|25.3.3
@types/node|24.10.1|25.0.6
@types/node|24.19.0|24.19.1
@types/react|19.3.0|19.3.3
@types/react|19.2.18|19.3.0
@types/react|19.2.17|19.3.0
@types/react|19.2.15|19.2.18
@types/react|19.0.10|19.2.18
@types/react|19.2.14|19.2.15
@types/react|19.2.7|19.2.8
typescript|6.0.3|7.0.2
typescript|6.0.2|6.0.3
typescript|5.9.3|6.0.3
typescript|5.9.3|7.0.2
typescript|5.9.2|6.0.3
typescript|5.8.3|6.0.3
vue-tsc|3.3.14|3.4.0
vue-tsc|3.3.13|3.3.14
vue-tsc|3.2.5|3.3.11
vue-tsc|2.2.10|3.2.5
vue-tsc|2.2.8|2.2.10
vue-tsc|2.2.2|2.2.8
eslint|10.14.0|10.15.0
eslint|10.15.0|10.16.0
eslint|10.8.0|10.8.1
eslint|8.57.0|8.57.1
eslint|8.56.0|8.57.0
eslint|8.54.0|8.56.0
eslint|10.14.0|10.16.0
eslint|10.13.0|10.14.0
eslint|10.10.0|10.12.0
eslint|10.9.1|10.10.0
eslint|10.8.1|10.10.0
eslint|10.0.2|10.10.0
vite|8.4.1|8.4.2
vite|8.4.0|8.4.1
vite|8.3.7|8.4.0
vite|8.3.6|8.3.8
vite|8.3.5|8.3.6
vite|8.3.4|8.3.5
vite|8.3.2|8.3.4
vite|8.3.0|8.3.3
vite|8.3.1|8.3.2
vite|8.2.2|8.3.1
vite|6.4.3|8.3.0
vite|7.3.5|7.3.7
@babel/core|8.1.4|8.1.5
@babel/core|8.1.3|8.1.4
@babel/core|7.24.6|7.24.7
@babel/core|7.24.5|7.24.6
@babel/core|7.23.7|7.23.9
@babel/core|7.23.6|7.23.7
@babel/core|8.1.2|8.1.7
@babel/core|8.0.10|8.1.5
@babel/core|8.1.0|8.1.3
@babel/core|8.0.1|8.1.2
@babel/core|8.0.1|8.1.0
@babel/core|8.0.7|8.0.10
@babel/core|8.0.6|8.0.7
@babel/core|7.29.6|8.0.6
vitest|5.1.1|5.1.2
vitest|5.1.0|5.1.1
vitest|5.0.5|5.1.0
vitest|5.0.3|5.1.0
vitest|4.1.4|5.0.4
vitest|5.0.2|5.0.3
vitest|4.1.10|5.0.3
vitest|4.1.9|5.0.1
vitest|4.1.2|5.0.0
vitest|4.0.18|5.0.0
vitest|4.1.11|4.1.12
vitest|4.1.8|4.1.11
vitest|3.2.6|4.1.11
@vitest/coverage-v8|5.1.1|5.1.2
@vitest/coverage-v8|5.1.0|5.1.1
@vitest/coverage-v8|5.0.3|5.1.0
@vitest/coverage-v8|4.1.10|5.0.3
@vitest/coverage-v8|4.1.11|4.1.12
@vitest/coverage-v8|3.2.4|4.1.11
@vitest/coverage-v8|4.1.7|4.1.10
@vitest/ui|4.1.7|4.1.10
@vitest/ui|4.1.0|4.1.5
@vitest/ui|4.0.14|4.0.16
@vitest/ui|3.2.4|4.0.14
@vitest/browser-playwright|4.1.11|4.1.12
react-dom|19.3.0|19.3.1
react-dom|19.2.6|19.2.7
react-dom|19.2.5|19.2.6
react-dom|19.2.4|19.2.5
react-dom|19.2.8|19.3.0
react-dom|19.2.7|19.2.8
react-dom|19.2.6|19.2.8
react-dom|19.2.3|19.2.8
react-dom|19.2.0|19.2.3
react-dom|19.1.1|19.2.0
react-dom|19.1.0|19.1.1
react-router-dom|6.21.3|6.22.0
react-router-dom|6.14.0|6.21.3
react-router-dom|6.15.0|6.19.0
react-router-dom|6.13.0|6.14.0
react-router-dom|6.11.2|6.13.0
postcss|8.5.33|8.5.34
postcss|8.5.32|8.5.33
postcss|8.5.14|8.5.15
postcss|8.5.10|8.5.14
postcss|8.4.38|8.4.39
postcss|8.4.31|8.4.32
postcss|8.5.34|8.5.35
postcss|8.5.31|8.5.33
postcss|8.5.28|8.5.33
postcss|8.5.31|8.5.32
postcss|8.5.29|8.5.32
postcss|8.5.30|8.5.31
sass|1.77.8|1.89.2
sass|1.77.4|1.77.6
sass|1.76.0|1.77.4
sass|1.69.5|1.69.7
sass|1.108.1|1.108.2
sass|1.107.1|1.108.2
workbox-window|7.3.0|7.4.0
workbox-window|7.4.0|7.4.1
workbox-window|7.1.0|7.3.0
workbox-window|7.0.0|7.1.0
storybook|10.6.3|10.6.8
storybook|10.6.0|10.6.3
storybook|10.0.0|10.6.2
storybook|10.5.10|10.6.0
storybook|10.4.6|10.5.10
storybook|10.4.1|10.4.6
storybook|10.4.0|10.4.1
storybook|10.3.5|10.4.0
@storybook/nextjs|10.6.3|10.6.8
@storybook/nextjs|10.6.0|10.6.3
@storybook/nextjs|10.5.10|10.6.0
@storybook/nextjs|10.4.6|10.5.10
@storybook/nextjs|10.4.1|10.4.6
@storybook/nextjs|10.4.0|10.4.1
@storybook/react-vite|10.0.0|10.6.2
@storybook/react-vite|8.4.5|9.0.8
@storybook/react-vite|8.1.1|8.4.5
`.trim().split('\n')
const samples = training.toString().trim().split('\n').map(row => JSON.parse(row))
const areas = {react: 'react-routing', routing: 'react-routing', build: 'build-pwa', pwa: 'build-pwa'}
const used = new Set()
const releaseKey = (row, side) => row.package + '@' + row[side]
function verify(row) {
  const {package: name, from, to, property, dependency} = row
  const donors = samples.filter(r => r.changes[name]?.[0] === from && r.changes[name]?.[1] === to)
  assert.ok(donors.length > 0)
  assert.deepEqual(row.cases, donors.map(r => r.id).sort())
  for (const donor of donors) {
    const area = donor.directions[name]
    assert.equal(row.area, areas[area] ?? area)
  }
  assert.notEqual(from, to)
  assert.ok(['peerDependencies', 'dependencies', 'engines'].includes(property))
  for (const [side, key] of [['from','before'], ['to','target']]) {
    const id = releaseKey(row, side)
    const version = releases[id]
    assert.equal(version.name, name)
    assert.equal(version.version, row[side])
    assert.match(version.integrity, /^sha512-[A-Za-z0-9+/]{86}==$/)
    assert.match(version.manifestSha256, /^[0-9a-f]{64}$/)
    const field = version.fields[property][dependency]
    assert.equal(row[key], field.value)
    assert.equal(row[key+'Optional'], field.optional)
    assert.equal(typeof field.optional, 'boolean')
    if (property !== 'peerDependencies' || field.value === null) assert.equal(field.optional, false)
    if (key === 'target' || field.value !== null) assert.match(field.value, /^[0-9x.^~<>= |+-]{1,100}$/)
  }
  return [name, from, to].join('|')
}
assert.equal(keys.length, new Set(keys).size)
assert.deepEqual(contracts.map(verify), keys)
assert.deepEqual(evidence.claims, contracts.map(row => ({
  package: row.package, from: row.from, to: row.to, check: 'test', outcome: 'passed'
})))
for (const r of contracts) {
  for (const side of ['from','to']) used.add(releaseKey(r, side))
  assert.throws(() => verify({...r, target: 'tampered'}))
  assert.throws(() => verify({...r, targetOptional: !r.targetOptional}))
  assert.throws(() => verify({...r, cases: []}))
}
assert.deepEqual([...used].sort(), Object.keys(releases).sort())
assert.equal(new Set(contracts.map(r => r.area)).size, 8)
console.log('Verified', contracts.length, 'release edges from', used.size, 'manifests and', 3*contracts.length, 'mutations')
