const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const { execFileSync } = require('node:child_process');

const DOMAIN = 'org.webkit.Playwright';
const KEY = 'AppleKeyboardUIMode';
const CONTROL_LABELS = new Set(['Open details', 'Close details', 'Reports', 'Absolute reports control']);
const TEST_IDS = new Set(['versions', 'route-title', 'location', 'panel', 'saved-value', 'transition-error', 'reports-relative', 'reports-absolute']);

function keyboardNavigation(browser, platform = process.platform, read = execFileSync) {
  if (browser !== 'webkit') return null;
  assert.equal(platform, 'darwin', 'The WebKit keyboard profile requires macOS');
  const actual = read('/usr/bin/defaults', ['read', DOMAIN, KEY], {
    encoding: 'utf8', timeout: 5000, maxBuffer: 1024,
  }).trim();
  assert.equal(actual, '2', 'Enable the application-specific WebKit keyboard navigation profile before replay');
  return { scope: 'application', domain: DOMAIN, key: KEY, value: Number(actual), observation: 'defaults-read' };
}

function publicActiveElement(observed) {
  if (!observed || typeof observed !== 'object') return { observation: 'unavailable' };
  const result = { observation: 'observed' };
  if (typeof observed.tagName === 'string' && /^[A-Z][A-Z0-9-]{0,30}$/.test(observed.tagName)) result.tagName = observed.tagName;
  if (typeof observed.documentHasFocus === 'boolean') result.documentHasFocus = observed.documentHasFocus;
  if (['draft', 'root'].includes(observed.id)) result.id = observed.id;
  if (TEST_IDS.has(observed.testId)) result.testId = observed.testId;
  if (CONTROL_LABELS.has(observed.control)) result.control = observed.control;
  return result;
}

async function activeElement(page, timeoutMs = 1000) {
  let timer;
  try {
    const observation = page.evaluate(() => {
      const node = document.activeElement;
      return node ? { tagName: node.tagName, id: node.id, testId: node.getAttribute('data-testid'),
        control: node.textContent?.trim().slice(0, 100), documentHasFocus: document.hasFocus() } : null;
    });
    return await Promise.race([
      observation.then(publicActiveElement, () => ({ observation: 'unavailable' })),
      new Promise(resolve => { timer = setTimeout(() => resolve({ observation: 'timeout' }), timeoutMs); }),
    ]);
  } catch {
    return { observation: 'unavailable' };
  } finally { clearTimeout(timer); }
}

function failureReport(state, error) {
  // This public fixture exports fixed stage names and recognised controls only.
  // Exception text and DOM content can contain local paths; retain a digest.
  const text = String(error?.message ?? error);
  const name = ['AssertionError', 'TimeoutError', 'Error'].includes(error?.name) ? error.name : 'Error';
  const observed = state.activeElement;
  const active = observed?.observation === 'observed' ? publicActiveElement(observed)
    : { observation: observed?.observation === 'timeout' ? 'timeout' : 'unavailable' };
  return {
    schema: 2, fixture: 'stageb-react-ui', status: 'failed', outcome: 'failed',
    node: process.version, platform: process.platform, architecture: process.arch,
    browser: state.browser,
    browserVersion: typeof state.browserVersion === 'string' && /^\d{1,5}(?:\.\d{1,5}){1,3}$/.test(state.browserVersion) ? state.browserVersion : null,
    keyboardNavigation: state.keyboardNavigation ?? null,
    failure: { step: state.step, variant: state.variant ?? null, viewport: state.viewport ?? null,
      activeElement: active, name,
      code: error?.code === 'ERR_ASSERTION' ? 'ERR_ASSERTION' : null,
      messageSha256: crypto.createHash('sha256').update(text).digest('hex') },
    completedScenarios: state.completedScenarios ?? 0,
    authority: 'DIAGNOSTIC_ONLY',
  };
}

module.exports = { keyboardNavigation, publicActiveElement, activeElement, failureReport };
