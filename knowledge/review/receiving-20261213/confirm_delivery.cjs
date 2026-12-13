'use strict'
// Audit every APPLICABLE row after scoring. No receiver code is loaded or executed.
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const {createHash} = require('node:crypto')
const {createRequire} = require('node:module')
const pinned = createRequire(path.join(__dirname,'independent','package.json'))
const classic = pinned('@yarnpkg/lockfile')
const semver = pinned('semver')
const [receiptFile, detailFile, contractFile] = process.argv.slice(2)
const sha = bytes => createHash('sha256').update(bytes).digest('hex')
const checked = (filename,hash) => {
  const data = fs.readFileSync(filename)
  assert.equal(sha(data),hash)
  return data.toString('utf8')
}
const receipt = JSON.parse(fs.readFileSync(receiptFile))
const details = JSON.parse(fs.readFileSync(detailFile))
const cases = checked(path.join(__dirname,'holdout.jsonl'),'c9e4137c5dadca2693100a13aac384f6d35c96e8a71f99cd1ead89d793690088')
  .trimEnd().split('\n').map(line=>JSON.parse(line))
const {contracts,releases} = JSON.parse(checked(contractFile,'d48336a2552eb8663c911cdd7d94ee23d3df6ee1532d5fc0ade25bb69c0c9874'))
assert.equal(receipt.edition.indexSha256,details.snapshot)
assert.equal(details.observations.length,receipt.exactCards.APPLICABLE)
const seen = new Set()
function observe(row,side,name,spec) {
  const file = (filename,suffix) => checked(path.join(__dirname,'receivers',row.id,side,filename),row.sha256[side+suffix])
  const manifest = JSON.parse(file('package.json','Manifest'))
  const lock = file(row.lock,'Lock')
  const owner = Object.assign(Object.create(null),manifest.dependencies,manifest.devDependencies,manifest.optionalDependencies)
  const dep=spec.dependency
  const version = side==='base' ? spec.from : spec.to
  const constraint = side==='base' ? spec.before : spec.target
  const release = releases[name+'@'+version]
  assert.equal(release.fields[spec.property][dep].value,constraint)
  let entry,child
  if (row.profile==='npm') {
    const packages = JSON.parse(lock).packages
    const root = 'node_modules/'+name
    entry = packages[root]
    assert.equal(entry.integrity,release.integrity)
    assert.ok(!entry.link && (!entry.name || entry.name===name))
    assert.ok(['dependencies','devDependencies','optionalDependencies'].some(k=>packages[''][k]?.[name]===owner[name]))
    const provider = packages[root+'/node_modules/'+dep] || packages['node_modules/'+dep]
    if (provider) {
      assert.ok(!provider.link && (!provider.name || provider.name===dep))
      child=provider.version
    } else {
      assert.equal(spec.property,'peerDependencies')
      assert.equal(entry.peerDependenciesMeta?.[dep]?.optional,true)
      assert.equal(owner[dep],undefined)
    }
  } else if (row.profile==='yarn-classic') {
    const parsed = classic.parse(lock)
    assert.equal(parsed.type,'success')
    entry = parsed.object[name+'@'+owner[name]]
    assert.equal(entry.integrity,release.integrity)
    child = parsed.object[dep+'@'+entry.dependencies[dep]].version
  } else {
    // A Berry package checksum does not identify the host Node version.
    assert.equal(spec.property,'engines')
    assert.equal(dep,'node')
    return {constraint,host:'UNKNOWN'}
  }
  assert.equal(entry.version,version)
  assert.equal(entry[spec.property][dep],constraint)
  if (child) assert.ok(semver.satisfies(child,constraint))
  return {constraint,provider:child||null}
}
const observations=details.observations.map(obs=>{
  const row=cases.find(x=>x.id===obs.id)
  const name=obs.name
  const [from,to]=row.changes[name]
  assert.ok(!seen.has(row.id+'|'+name))
  seen.add(row.id+'|'+name)
  const edges=contracts.filter(e=>e.package===name && e.from===from && e.to===to)
  assert.equal(edges.length,1)
  const edge=edges[0]
  assert.ok(obs.action.includes(name+'@'+to) && obs.action.includes(edge.dependency) &&
            obs.action.includes(edge.target) && obs.check.length>20)
  const base=observe(row,'base',name,edge)
  const head=observe(row,'head',name,edge)
  let finding
  if (head.host==='UNKNOWN') finding='HOST_UNVERIFIED'
  else if (base.provider===null && head.provider===null) {
    assert.ok(edge.beforeOptional && edge.targetOptional && obs.action.includes('optional'))
    finding='OPTIONAL_PEER_ABSENT'
  } else if (head.provider===base.provider && semver.satisfies(base.provider,head.constraint)) {
    finding='HELD_PROVIDER_FITS'
  } else {
    assert.ok(!semver.satisfies(base.provider,head.constraint) && semver.satisfies(head.provider,head.constraint))
    finding='OLD_PROVIDER_EXCLUDED'
  }
  return {...obs,project:row.project,url:'https://github.com/'+row.project+'/commit/'+row.head,
          profile:row.profile,from,to,dependency:edge.dependency,base,head,finding}
})
const counts={}
for (const record of observations) counts[record.finding]=(counts[record.finding]||0)+1
process.stdout.write(JSON.stringify({scope:'SUPPLEMENTARY_STATIC_EDGE_CHECK',snapshot:details.snapshot,counts,observations},null,2)+'\n')
