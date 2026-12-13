'use strict'
const {test} = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')
const dir = path.join(__dirname, '..', 'knowledge', 'review', 'receiving-20261213')
const raw = name => fs.readFileSync(path.join(dir, name))
const read = name => JSON.parse(raw(name))
const lines = name => raw(name).toString().trimEnd().split('\n').map(row => JSON.parse(row))
const digest = name => crypto.createHash('sha256').update(raw(name)).digest('hex')
const training = lines('training.jsonl')
const reserved = lines('holdout.jsonl')
const release = read('proposal/manifest.json')
const preview = read('proposal/preview.json')

test('public wave retains the predeclared cohorts, oracle and score function', () => {
  assert.equal(digest('training.jsonl'),'037131002e3dc6b6bf1ac1d308257675c7922a386b2b905dc2826cffe8dc15bb')
  assert.equal(digest('holdout.jsonl'),'c9e4137c5dadca2693100a13aac384f6d35c96e8a71f99cd1ead89d793690088')
  for (const row of raw('acceptance.sha256').toString().trim().split('\n')) {
    const [sha, name] = row.split('  ')
    assert.equal(digest(name), sha)
  }
  const all = training.concat(reserved)
  const projects = rows => new Set(rows.map(r => r.project.toLowerCase())).size
  assert.equal(new Set(all.map(r => r.head)).size,363)
  assert.deepEqual([projects(training),projects(reserved),projects(all)],[51,40,91])
  assert.equal(all.filter(r => Object.keys(r.changes).length > 1).length,250)
  assert.equal(all.filter(r => Object.values(r.changes).every(([a,b]) => a.split('.')[0] === b.split('.')[0])).length,249)
  const profiles = ['npm','pnpm','yarn-classic','yarn-berry','yarn-pnp']
  for (const p of profiles) assert.equal(reserved.filter(r => r.profile===p).length,15)
})

test('each historical stdio receipt covers every case and binds the installed reader', () => {
  for (const name of ['before','treatment-r111','trained-r111','trained-candidate','final-r111','final-candidate']) {
    const r = read(name+'/results.json')
    const s = read(name+'/stdio.json')
    assert.equal(s.cohort,digest('holdout.jsonl'))
    assert.equal(s.installedRecordSha256,r.runtime.distRecordSha256)
    assert.equal(s.indexSha256,r.edition.indexSha256)
    assert.equal(s.handlerResponsesSha256,digest(name+'/responses.jsonl'))
    assert.equal(s.equal,75)
    assert.equal(s.queries,285)
    assert.deepEqual(s.observed.map(o => o.id),reserved.map(o => o.id))
    assert.ok(s.observed.every(x => x.equal === true))
    assert.deepEqual(r.cases.map(o => o.id),reserved.map(o => o.id))
    if (name.endsWith('candidate')) assert.equal(s.publisherVerified,false)
    if (release.installed[name]) assert.deepEqual(r.summary,release.installed[name])
  }
  const a = read('final-r111/results.json')
  const b = read('final-candidate/results.json')
  assert.deepEqual(a.runtime,b.runtime)
  assert.equal(b.edition.indexSha256,preview.installedV4.indexSha256)
  assert.deepEqual(a.cases.map(c => c.useful),b.cases.map(c => c.useful))
  assert.equal(b.summary.thresholdPassed,true)
  assert.equal(release.promotionSha256,digest('proposal/promotion.patch'))
  assert.equal(preview.productionKeyRefusedTestSignature,true)
  assert.equal(Object.values(release.recordsAdded).reduce((a,b) => a+b,0),63)
  for (const edition of Object.values(preview.editions)) {
    assert.ok(edition.tamperRejected)
    assert.equal(edition.records,1614)
  }
})

test('same 137 signed controls, zero contradicted or missing-input positives', () => {
  const prev = read('controls/baseline-replay.json')
  const next = read('controls/matrix-v4.json')
  for (const key of ['baseline-replay','matrix-v4']) {
    const log = read('controls/'+key+'-log.json')
    assert.equal(log.resultsSha256,digest('controls/'+key+'.json'))
    assert.equal(log.controlsSha256,'0d2ecae1980bbcbc3be766c0a5c0292852213bcf86114142c63105ba191d83be')
  }
  const spec = rows => rows.map(({mode,case:name,expected}) => [mode,name,expected])
  assert.deepEqual(spec(prev),spec(next))
  assert.equal(new Set(spec(next).map(row => JSON.stringify(row))).size,137)
  for (const [kind,n] of [['APPLICABLE',5],['UNKNOWN',22],['NOT_APPLICABLE',110]]) {
    assert.equal(next.filter(r => r.expected === kind && r.actual === kind).length,n)
  }
})
