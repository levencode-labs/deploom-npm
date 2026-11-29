'use strict';
const assert = require('node:assert/strict');
const {test} = require('node:test');
const {assertHeldRefusal} = require('./check.cjs');

test('held arm requires the target package to reject the exact baseline peer', () => {
  const args = ['@vitest/coverage-v8', '2.0.0', 'vitest', '1.0.0'];
  const lines = [
    'code ERESOLVE',
    'Found: vitest@1.0.0',
    'peer vitest@"2.0.0" from @vitest/coverage-v8@2.0.0',
  ];
  const log = entries => entries.map(line => 'npm error ' + line).join('\n');
  assert.deepEqual(assertHeldRefusal(1, log(lines), ...args), lines);
  assert.throws(() => assertHeldRefusal(0, log(lines), ...args), /must fail/);
  for (const wrong of [
    ['code E404', lines[1], lines[2]],
    [lines[0], 'Found: vitest@2.0.0', lines[2]],
    [lines[0], lines[1], 'peer vite@"6.0.0" from @vitest/coverage-v8@2.0.0', '@vitest/coverage-v8@2.0.0'],
    [lines[0], lines[1], 'peer vitest@"2.0.0" from @vitest/ui@2.0.0', '@vitest/coverage-v8@2.0.0'],
  ]) {
    assert.throws(() => assertHeldRefusal(1, log(wrong), ...args), /expected held peer refusal/);
  }
});
