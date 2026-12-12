'use strict';
// Cross-check the actual display adapters on the *same* MCP tool report.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const cli = require(path.resolve(process.argv[2], 'bin/diagnose.cjs'));
const ui = require(path.resolve(process.argv[3], 'docs/diagnostics-model.js'));
const raw = fs.readFileSync(0, 'utf8');
const report = JSON.parse(raw);
const view = ui.parse(raw);
const human = cli.humanReadable({...report, selection: {version: null, source:'PROJECTION_TEST'}, activeProfiles: {}});
assert.equal(view.status, report.status);
assert.equal(view.ok, report.ok);
const comparison = report.knowledgeStates?.comparison;
if (comparison) {
  for (const key of ['referenceRevision', 'status', 'typedReader', 'revisionGap'])
    assert.equal(view.comparison[key], comparison[key]);
  assert.ok(human.includes(`Knowledge baseline r${comparison.referenceRevision}: ${comparison.status}. Typed reader: ${comparison.typedReader}.`));
}
assert.equal(view.runtime.coreRevision, report.runtime.coreRevision);
assert.equal(view.sources.length, Object.keys(report.sources).length);
assert.deepEqual(view.knowledgeQuery.diagnosis, report.knowledgeQuery.diagnosis);
assert.ok(human.includes(report.knowledgeQuery.diagnosis.code));
assert.deepEqual(view.nextActions, report.nextActions);
for (const source of view.sources) {
  const row = report.sources[source.name];
  assert.equal(source.status, row.status);
  assert.deepEqual(source.dimensions, row.dimensions);
  assert.deepEqual(source.diagnosis, row.diagnosis);
  assert.equal(source.lastRefresh.status, row.lastRefresh.status);
  assert.ok(human.includes(source.name + ': ' + row.status));
  assert.ok(human.includes(row.diagnosis.explanation));
  assert.equal(source.lastRefresh.observations?.total, row.lastRefresh.observations?.total);
  const failure = row.lastRefresh.observations?.failure;
  if (failure) {
    assert.deepEqual(source.lastRefresh.observations.failure, failure);
    assert.ok(human.includes(failure.mechanism + ' / HTTP ' + failure.httpStatus));
  }
}
assert.ok(!human.includes('private-query-canary'));
assert.ok(!raw.includes('private-query-canary'));
console.log(JSON.stringify({sources:view.sources.length, bytes:Buffer.byteLength(raw)}));
