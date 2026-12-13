'use strict'

// Re-read both upstream sides through independent JS parsers, with no receiver code execution.
// Captures declaration blockers; it cannot attest installation or API compatibility.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { createHash } = require('node:crypto')
const classic = require('@yarnpkg/lockfile')
const { parseSyml } = require('@yarnpkg/parsers')
const YAML = require('yaml')
const semver = require('semver')

const hash = bytes => createHash('sha256').update(bytes).digest('hex')
const root = path.resolve(__dirname, '..')
const raw = fs.readFileSync(path.join(root,'holdout.jsonl'))
assert.equal(hash(raw),'c9e4137c5dadca2693100a13aac384f6d35c96e8a71f99cd1ead89d793690088')
const cases = raw.toString('utf8').trimEnd().split('\n').map(line => JSON.parse(line))
const fields = ['dependencies','devDependencies','optionalDependencies']
function observe (entry, side) {
  const read = (name, key) => {
    const bytes = fs.readFileSync(path.join(root, 'receivers', entry.id, side, name))
    assert.equal(hash(bytes), entry.sha256[side+key])
    return bytes.toString('utf8')
  }
  const manifest = JSON.parse(read(entry.manifest,'Manifest'))
  const lock = read(entry.lock,'Lock')
  const names = Object.assign({}, ...fields.map(field => manifest[field]))
  const declared = Object.create(null)
  let get
  switch (entry.profile) {
    case 'npm': {
      const { packages } = JSON.parse(lock)
      get = p => {
        assert.ok(fields.some(f => packages[''][f]?.[p] === names[p]))
        return packages['node_modules/'+p].version
      }
      break
    }
    case 'pnpm': {
      const docs = YAML.parseAllDocuments(lock)
      for (const doc of docs) assert.deepEqual(doc.errors, [])
      const { importers, packages } = docs.at(-1).toJS()
      const values = Object.assign({}, ...fields.map(f => importers['.'][f]))
      const file = 'pnpm-workspace.yaml'
      const ws = entry.sha256[side+':'+file] ? YAML.parse(read(file, ':'+file)) : {}
      get = p => {
        const { specifier, version } = values[p]
        assert.equal(specifier, names[p])
        const v = version.split('(')[0]
        assert.ok(packages[p+'@'+v])
        if (specifier.startsWith('catalog:')) {
          const key = specifier.slice(8) || 'default'
          declared[p] = (key === 'default' ? ws.catalog : ws.catalogs?.[key])?.[p] ?? null
        }
        return v
      }
      break
    }
    case 'yarn-classic': {
      const parsed = classic.parse(lock)
      assert.equal(parsed.type,'success')
      get = p => parsed.object[p+'@'+names[p]].version
      break
    }
    case 'yarn-berry':
    case 'yarn-pnp': {
      const mode = parseSyml(read('.yarnrc.yml', ':.yarnrc.yml')).nodeLinker
      assert.equal(mode, entry.profile === 'yarn-pnp' ? 'pnp' : 'node-modules')
      const records = new Map()
      for (const [keys, value] of Object.entries(parseSyml(lock))) {
        for (const key of keys.split(', ')) {
          assert.ok(!records.has(key))
          records.set(key, value)
        }
      }
      get = p => {
        const hit = records.get(p+'@npm:'+names[p])
        assert.equal(hit.resolution, p+'@npm:'+hit.version)
        return hit.version
      }
      break
    }
    default: throw Error('Unknown profile')
  }
  for (const [p,versions] of Object.entries(entry.changes)) {
    declared[p] = names[p]
    const expected = versions[side === 'base' ? 0 : 1]
    assert.equal(get(p),expected,entry.id+' '+side+' '+p)
    if (side === 'head') assert.equal(expected,entry.expected.exactRootTargets[p])
  }
  for (const [p,v] of Object.entries(entry.retained)) assert.equal(get(p),v,entry.id+' '+side+' '+p)
  return declared
}
const accepts = (v, range) => typeof range === 'string' && semver.validRange(range) !== null
  ? semver.satisfies(v,range) : null
const report = cases.map(c => {
  const before = observe(c,'base'), after = observe(c,'head')
  const checks = Object.entries(c.changes).map(([name,[from,to]]) => {
    assert.ok(semver.gt(to,from))
    return {name, from, to, baseSpec:before[name], headSpec:after[name],
      baseAcceptsSource:accepts(from,before[name]), baseAcceptsTarget:accepts(to,before[name]),
      headAcceptsTarget:accepts(to,after[name])}
  })
  return {id:c.id, profile:c.profile, checkedRetained:Object.keys(c.retained).length, checks}
})
process.stdout.write(report.map(c => JSON.stringify(c)+'\n').join(''))
