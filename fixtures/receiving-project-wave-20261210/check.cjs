'use strict';
// First-party immutable check: replay the admission boundary against the retained
// native, upstream-project logs. No registry access, new lock, or project mutation.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {spawnSync} = require('node:child_process');
const claims = [
  ['T01', 'typescript', '4.9.5', '5.9.2', 'typecheck', 'NO_CHANGE'],
  ['T02', 'typescript', '5.9.2', '6.0.3', 'typecheck', 'PASS_REPAIRED'],
  ['R01', 'react', '19.1.1', '19.3.1', 'test', 'NO_CHANGE'],
  ['R02', 'react-dom', '19.0.0', '19.3.1', 'test', 'NO_CHANGE'],
  ['V01', 'vite', '6.3.5', '7.1.3', 'test', 'PASS_REPAIRED'],
  ['V02', 'vite', '7.0.6', '7.1.3', 'test', 'PASS_REPAIRED'],
  ['E01', 'eslint', '9.15.0', '9.33.0', 'lint', 'NO_CHANGE'],
  ['E02', '@eslint/js', '9.28.0', '9.33.0', 'lint', 'NO_CHANGE'],
  ['D01', 'jsdom', '26.1.0', '27.0.0', 'test', 'NO_CHANGE'],
  ['D02', '@testing-library/jest-dom', '5.11.6', '6.9.1', 'test', 'PASS_REPAIRED'],
];
const read = name => readFileSync(join(__dirname, name));
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const matchLock = (lock, expected) => assert.equal(sha(lock), expected, 'INPUT_DIGEST_MISMATCH');
const cohort = JSON.parse(read('cohort-v1.json'));
assert.equal(sha(read('cohort-v1.json')), '2034a80dc6645c0e87b6009de912229c0398c62b19bcbd15effdb13b4ce06801');
assert.equal(sha(read('matrix-v1.json')), '204cdd196a566ec9a03839324ad8cf5fbe7165638936bef0ff90bf6a67d06de8');
const verified = spawnSync('python', [join(__dirname, 'verify_native.py')], {encoding:'utf8',timeout:60000});
assert.equal(verified.status, 0, verified.stderr);
const receipts = JSON.parse(verified.stdout);
assert.equal(receipts.length, 14);
const reviewed = JSON.parse(read('evidence.json'));
assert.equal(reviewed.fixtureSha256, sha(readFileSync(__filename)));
assert.deepEqual(reviewed.claims, claims.map(([, pkg, from, to, check]) => ({package:pkg,from,to,check,outcome:'passed'})));
for (const [id, pkg, from, to, check, status] of claims) {
  const scenario = cohort.cases.find(c => c.id === id);
  assert.deepEqual(scenario.changes[pkg], [from,to]);
  const project = cohort.projects[scenario.project];
  const acquisition = JSON.parse(read(`acquisition/${scenario.project}/result.json`));
  const original = acquisition.baseline.inputs.find(x => x.sourcePath === project.lock);
  const lock = read(original.path);
  matchLock(lock, original.sha256);
  assert.throws(() => matchLock(lock, '0'.repeat(64)), /INPUT_DIGEST_MISMATCH/);
  const rows = receipts.filter(r => r.case === id);
  assert.equal(rows.length, ['E01','R01'].includes(id) ? 3 : 1);
  for (const row of rows) {
    assert.equal(row.status, status);
    assert.equal(row.sourceCommit, project.commit);
    assert.equal(row.baselineLockSha256, original.sha256);
    assert.equal(row.evidenceLevel, check === 'typecheck' ? 'typecheck' : 'behavior');
    assert.equal(row.negativeControls[0].artifactSha256, original.sha256);
  }
}
console.log(JSON.stringify({qualifiedNativeCells:receipts.length,acceptedScenarios:claims.length,projectStatus:'UNKNOWN'}));
