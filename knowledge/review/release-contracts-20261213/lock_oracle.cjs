'use strict'
// Only read the restored upstream files. No recipient package is installed or executed.
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const {createHash} = require('node:crypto')
const {createRequire} = require('node:module')
const [inputs, tools, fixture] = process.argv.slice(2,5).map(p => path.resolve(p))
const pinned = createRequire(path.join(tools, 'package.json'))
const yaml = pinned('yaml')
const semver = pinned('semver')
const classic = pinned('@yarnpkg/lockfile')
const {parseSyml} = pinned('@yarnpkg/parsers')
const sha = x => createHash('sha256').update(x).digest('hex')
const data = fs.readFileSync(path.join(__dirname, 'cohort.jsonl'))
assert.equal(sha(data),'de48ca295f8474d3853e2a352e3a448f27183b5dfeb37c9b679abefc7ecf07f3')
const cases = data.toString('utf8').trimEnd().split('\n').map(x => JSON.parse(x))
const {contracts, releases} = JSON.parse(fs.readFileSync(fixture))
const byEdge = new Map(contracts.map(c => [[c.package, c.from, c.to].join('|'), c]))
const fields = ['dependencies', 'devDependencies', 'optionalDependencies']
function read(row, side) {
  function file(name, suffix) {
    const bytes = fs.readFileSync(path.join(inputs, row.id, side, name))
    assert.equal(sha(bytes), row.sha256[side + suffix])
    return bytes.toString('utf8')
  }
  const owner = JSON.parse(file('package.json','Manifest'))
  const specs = Object.assign(Object.create(null), ...fields.map(f => owner[f]))
  const lock = file(row.lock,'Lock')
  if (row.profile === 'npm') {
    const {packages} = JSON.parse(lock)
    return name => {
      const key = 'node_modules/' + name
      const entry = packages[key]
      assert.ok(fields.some(f => packages[''][f]?.[name] === specs[name]))
      assert.ok(!entry.link && entry.integrity && (!entry.name || entry.name === name))
      return {entry, child:dep => (packages[key+'/node_modules/'+dep] || packages['node_modules/'+dep])?.version}
    }
  }
  if (row.profile === 'pnpm') {
    const docs = yaml.parseAllDocuments(lock)
    for (const doc of docs) assert.deepEqual(doc.errors, [])
    const doc = docs.at(-1).toJS()
    const {packages, snapshots, importers} = doc
    const importer = importers ? importers['.'] : doc
    const direct = Object.assign(Object.create(null), ...fields.map(f => importer[f]))
    return name => {
      const binding = direct[name]
      assert.equal(String(binding.specifier),specs[name])
      const v = String(binding.version).split('(')[0]
      const key = name+'@'+v
      const info = packages[key] || packages['/'+key] || packages['/'+name+'@'+binding.version]
      assert.ok(info)
      const graph = snapshots?.[name+'@'+binding.version] || info
      return {entry:{...info,version:v}, child:dep => {
        const val = graph.dependencies?.[dep] ?? graph.optionalDependencies?.[dep]
        if (val == null) return
        const child = String(val).split('(')[0]
        if (packages[dep+'@'+child] || packages['/'+dep+'@'+child]) return child
      }}
    }
  }
  if (row.profile === 'yarn-classic') {
    const result = classic.parse(lock)
    assert.equal(result.type,'success')
    return name => {
      const entry = result.object[name+'@'+specs[name]]
      return {entry, child:dep => result.object[dep+'@'+entry.dependencies?.[dep]]?.version}
    }
  }
  const mode = parseSyml(file('.yarnrc.yml','YarnConfig')).nodeLinker
  assert.equal(mode, row.profile === 'yarn-berry' ? 'node-modules' : 'pnp')
  const yarn = new Map()
  for (const [keys,item] of Object.entries(parseSyml(lock))) {
    for (const k of keys.split(', ')) {
      assert.ok(!yarn.has(k))
      yarn.set(k,item)
    }
  }
  return name => {
    const entry = yarn.get(name+'@npm:'+specs[name])
    assert.equal(entry.resolution,name+'@npm:'+entry.version)
    return {entry, child:dep => yarn.get(dep+'@'+entry.dependencies?.[dep])?.version}
  }
}
for (const row of cases) {
  if (process.argv[5] && row.profile !== process.argv[5]) continue
  const source = read(row,'base')
  const target = read(row,'head')
  for (const [name,[from,to]] of Object.entries(row.changes)) {
    const old = source(name)
    const next = target(name)
    assert.equal(old.entry.version,from)
    assert.equal(next.entry.version,to)
    const edge = byEdge.get([name,from,to].join('|'))
    const fact = {id:row.id, name, from, to, profile:row.profile, proof:'unmatched'}
    if (edge) {
      const {dependency:dep, property:prop} = edge
      const after = next.entry[prop]?.[dep]
      const beforeChild = old.child(dep)
      const child = next.child(dep)
      const registry = releases[name+'@'+to]
      const integrity = next.entry.integrity || next.entry.resolution?.integrity
      const integrityMatches = typeof integrity === 'string' && integrity === registry.integrity
      const ok = typeof child === 'string' && semver.valid(child) && semver.satisfies(child,edge.target)
      const declared = row.profile === 'pnpm' && prop === 'dependencies' ? undefined : after
      const exactDeclaration = typeof declared === 'string' && declared.replace(/^npm:/,'') === edge.target
      fact.proof = exactDeclaration ? 'declaration' : integrityMatches && ok ? 'provider' : 'unconfirmed'
      if (typeof declared === 'string' && !exactDeclaration) fact.proof='conflict'
      Object.assign(fact,{dep,prop,range:edge.target,declared,beforeChild,child,integrityMatches,
                         oldSatisfies:semver.valid(beforeChild) ? semver.satisfies(beforeChild,edge.target) : null,
                         newSatisfies:semver.valid(child) ? Boolean(ok) : null})
    }
    process.stdout.write(JSON.stringify(fact)+'\n')
  }
}
