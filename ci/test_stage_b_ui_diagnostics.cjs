const assert = require('node:assert/strict');
const test = require('node:test');
const diagnostics = require('../fixtures/stageb-react-ui/diagnostics.cjs');

test('macOS WebKit requires the actual application-specific preference read-back', () => {
  let calls = 0;
  const read = (file, args, options) => {
    calls += 1;
    assert.equal(file, '/usr/bin/defaults');
    assert.deepEqual(args, ['read', 'org.webkit.Playwright', 'AppleKeyboardUIMode']);
    assert.equal(options.timeout, 5000);
    assert.equal(options.maxBuffer, 1024);
    return '2\n';
  };
  assert.deepEqual(diagnostics.keyboardNavigation('webkit', 'darwin', read), {
    scope: 'application', domain: 'org.webkit.Playwright', key: 'AppleKeyboardUIMode', value: 2, observation: 'defaults-read',
  });
  assert.equal(calls, 1);
  assert.equal(diagnostics.keyboardNavigation('chromium', 'linux', () => { throw Error('Must not read macOS preferences'); }), null);
  for (const value of ['0', '1', '3', '', '2 extra']) {
    assert.throws(() => diagnostics.keyboardNavigation('webkit', 'darwin', () => value), /keyboard navigation profile/);
  }
  assert.throws(() => diagnostics.keyboardNavigation('webkit', 'darwin', () => { throw Error('Missing preference'); }), /Missing preference/);
  assert.throws(() => diagnostics.keyboardNavigation('webkit', 'linux', read), /requires macOS/);
});

test('active-element diagnostics retain only bounded public fixture identifiers', async () => {
  const actual = await diagnostics.activeElement({ evaluate: async () => ({
    tagName: 'BUTTON', id: 'private-id', testId: 'private-test-id', control: 'Open details',
    documentHasFocus: true, outerHTML: '<secret>',
  }) });
  assert.deepEqual(actual, { observation: 'observed', tagName: 'BUTTON', control: 'Open details', documentHasFocus: true });
  assert.deepEqual(diagnostics.publicActiveElement({ tagName: 'X'.repeat(100000), control: 'secret'.repeat(100000) }), { observation: 'observed' });
  assert.deepEqual(await diagnostics.activeElement({ evaluate: async () => { throw Error('Browser gone'); } }), { observation: 'unavailable' });
  assert.deepEqual(await diagnostics.activeElement({ evaluate: () => new Promise(() => {}) }, 5), { observation: 'timeout' });
});

test('an assertion failure stays failed and retains the actual stage without exception text', () => {
  const error = new assert.AssertionError({ message: 'Failure in /private/local/project', actual: false, expected: true });
  const report = diagnostics.failureReport({ browser: 'webkit', browserVersion: '26.0', step: 'input-tab-focus',
    variant: 'baseline', viewport: 'desktop', activeElement: { observation: 'observed', tagName: 'BODY' } }, error);
  assert.equal(report.status, 'failed');
  assert.equal(report.authority, 'DIAGNOSTIC_ONLY');
  assert.equal(report.failure.step, 'input-tab-focus');
  assert.equal(report.failure.activeElement.tagName, 'BODY');
  assert.equal(report.failure.code, 'ERR_ASSERTION');
  assert.match(report.failure.messageSha256, /^[a-f0-9]{64}$/);
  assert.ok(JSON.stringify(report).length < 1500);
  assert.ok(!JSON.stringify(report).includes('/private'));
  const unsafe = diagnostics.failureReport({ browser: 'webkit', browserVersion: '/private/version', step: 'input-tab-focus',
    activeElement: { observation: 'observed', tagName: 'BODY', outerHTML: '<secret>', control: 'secret' } }, error);
  assert.equal(unsafe.browserVersion, null);
  assert.deepEqual(unsafe.failure.activeElement, { observation: 'observed', tagName: 'BODY' });
});
