'use strict'
// Verify one declared peer edge per transition. No resolver, tarball or build claim.
const fs = require('node:fs')
const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const semver = require('semver')
const bytes = fs.readFileSync(__dirname + '/peers.json')
assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'), '699fc96d8eacee2d1545e9523112d31d49cd0e48878123e61c5a0a5e7cc2e27c')
const cases = JSON.parse(bytes)
const training = fs.readFileSync(__dirname + '/../../knowledge/review/receiving-20261213/training.jsonl', 'utf8')
const cohort = new Map(training.trimEnd().split('\n').map(line => {const r = JSON.parse(line); return [r.id,r]}))
const expected = [
  "@babel/preset-env|7.24.5|7.24.6|npm|@babel/core|7.24.5|7.24.6",
  "@babel/preset-env|7.24.6|7.24.7|npm|@babel/core|7.24.6|7.24.7",
  "@babel/preset-env|8.0.1|8.1.5|yarn-berry|@babel/core|8.1.2|8.1.7",
  "@babel/preset-react|7.12.13|7.18.6|yarn-classic|@babel/core|7.13.10|7.18.9",
  "@babel/preset-react|7.18.6|7.23.3|yarn-berry|@babel/core|7.22.9|7.23.3",
  "@babel/preset-react|7.23.3|7.24.1|yarn-berry|@babel/core|7.23.7|7.24.5",
  "@storybook/nextjs|10.3.5|10.4.0|yarn-berry|storybook|10.3.5|10.4.0",
  "@storybook/nextjs|10.4.6|10.5.10|yarn-berry|storybook|10.4.6|10.5.10",
  "@storybook/nextjs|10.5.10|10.6.0|yarn-berry|storybook|10.5.10|10.6.0",
  "@storybook/react-vite|10.0.0|10.6.2|pnpm|storybook|10.0.0|10.6.2",
  "@storybook/react-vite|7.3.1|7.5.3|yarn-berry|vite|4.4.8|4.5.0",
  "@storybook/react-vite|7.5.3|8.0.0|yarn-berry|vite|4.5.0|4.5.0",
  "@storybook/react-vite|8.0.0|8.1.1|yarn-berry|vite|4.5.0|4.5.3",
  "@testing-library/react|14.1.2|14.2.1|yarn-pnp|react|18.2.0|18.2.0",
  "@testing-library/react|16.3.0|16.3.1|pnpm|react|19.2.0|19.2.3",
  "@testing-library/react|16.3.2|16.3.3|yarn-berry|react|19.2.8|19.3.0",
  "@types/react-dom|19.2.3|19.2.4|pnpm|@types/react|19.2.15|19.2.18",
  "@typescript-eslint/eslint-plugin|5.27.0|5.28.0|yarn-pnp|eslint|8.16.0|8.17.0",
  "@typescript-eslint/parser|5.27.0|5.28.0|yarn-pnp|eslint|8.16.0|8.17.0",
  "@vitejs/plugin-react|3.1.0|4.0.0|yarn-pnp|vite|4.1.4|4.3.4",
  "@vitejs/plugin-react|4.0.0|4.0.1|yarn-pnp|vite|4.3.9|4.3.9",
  "@vitest/coverage-v8|3.2.4|4.1.11|yarn-pnp|vitest|3.2.6|4.1.11",
  "@vitest/coverage-v8|4.1.0|4.1.5|pnpm|vitest|4.1.0|4.1.5",
  "postcss-loader|6.2.1|8.1.1|npm|postcss|8.4.33|8.4.38",
  "react-dom|19.2.4|19.2.5|pnpm|react|19.2.4|19.2.5",
  "react-dom|19.2.5|19.2.6|pnpm|react|19.2.5|19.2.6",
  "react-dom|19.2.5|19.2.6|yarn-berry|react|19.2.5|19.2.6",
  "react-dom|19.2.6|19.2.7|pnpm|react|19.2.6|19.2.7",
  "react-router|8.4.0|8.5.1|yarn-berry|react|19.3.0|19.3.0",
  "react-router|8.5.1|8.5.3|pnpm|react|19.3.1|19.3.1",
  "react-router-dom|6.11.1|6.11.2|yarn-pnp|react|18.2.0|18.2.0",
  "react-router-dom|6.11.2|6.13.0|yarn-pnp|react|18.2.0|18.2.0",
  "react-router-dom|6.13.0|6.14.0|yarn-pnp|react|18.2.0|18.2.0",
  "react-router-dom|6.8.2|6.11.1|yarn-pnp|react|18.2.0|18.2.0",
  "sass-loader|12.6.0|14.1.1|npm|sass|1.69.7|1.72.0",
  "sass-loader|13.3.2|14.0.0|npm|sass|1.69.5|1.69.7",
  "sass-loader|14.0.0|14.1.1|npm|sass|1.69.7|1.71.0",
  "sass-loader|14.1.1|14.2.1|npm|sass|1.72.0|1.76.0",
  "storybook|10.3.5|10.4.0|yarn-berry|@types/react|19.2.14|19.2.14",
  "storybook|10.5.10|10.6.0|yarn-berry|@types/react|19.2.18|19.3.0",
  "vite-plugin-pwa|1.3.0|2.0.0|pnpm|workbox-window|7.4.1|7.4.1",
  "vitest|3.2.6|4.1.11|yarn-pnp|@vitest/coverage-v8|3.2.4|4.1.11"
]
function confirm(r) {
  const row = cohort.get(r.id)
  assert.equal(row.head, r.head)
  assert.equal(row.project, r.project)
  assert.equal(row.profile, r.profile)
  assert.equal(row.managerVersion, r.managerVersion)
  assert.equal(row.baseManagerVersion, r.managerVersion)
  assert.deepEqual(row.changes[r.package], [r.from, r.to])
  assert.deepEqual(row.changes[r.peer] ?? [row.retained[r.peer],row.retained[r.peer]], [r.before, r.after])
  const [base, head] = r.releases
  assert.deepEqual([base.name,base.version,head.name,head.version],[r.package,r.from,r.package,r.to])
  assert.equal(head.peerDependencies[r.peer], r.range)
  assert.equal(!!head.peerDependenciesMeta?.[r.peer]?.optional, r.optional)
  assert.ok(semver.satisfies(r.after, r.range))
  assert.equal(semver.satisfies(r.before, r.range), r.heldFits)
  return [r.package,r.from,r.to,r.profile,r.peer,r.before,r.after].join('|')
}
assert.deepEqual(cases.map(confirm), expected)
for (const r of cases) {
  assert.throws(() => confirm({...r, heldFits: !r.heldFits}))
  assert.throws(() => confirm({...r, to: '0.0.0-invalid'}))
}
async function refresh() {
  const done = new Set()
  for (const row of cases) for (const d of row.releases) {
    const name = encodeURIComponent(d.name).replace('%40','@')
    const url = 'https://registry.npmjs.org/' + name + '/' + d.version
    if (done.has(url)) continue
    const response = await fetch(url, {redirect:'error', signal:AbortSignal.timeout(30000)})
    assert.equal(response.status,200)
    const live = await response.json()
    for (const key of Object.keys(d)) {
      assert.deepEqual(key==='integrity' ? live.dist.integrity : live[key] ?? null, d[key])
    }
    done.add(url)
  }
  console.log('Live release identities corroborated',done.size)
}
console.log('Verified peer edges',cases.length,'held version outside target range',cases.filter(x => !x.heldFits).length)
if (process.argv.includes('--live')) refresh().catch(e => {console.error(e);process.exitCode = 1})
