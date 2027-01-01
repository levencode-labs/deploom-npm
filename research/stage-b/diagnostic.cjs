'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');

function verify(kind, text) {
  const lines = text.split(/\r?\n/);
  if (kind === 'vue-peer') {
    const errors = lines.filter(line => line.startsWith('npm error '));
    assert.ok(errors.includes('npm error code ERESOLVE'), 'missing ERESOLVE');
    assert.ok(errors.includes('npm error Found: vite@8.3.8'), 'wrong Vite version');
    const cause = errors.indexOf('npm error Could not resolve dependency:');
    assert.ok(cause >= 0, 'missing npm conflict');
    assert.equal(errors[cause + 1],
      'npm error peer vite@"^4.0.0 || ^5.0.0" from @vitejs/plugin-vue@4.5.0',
      'unexpected peer conflict');
    return;
  }
  const expected = {
    held: /^packages\/app\/tsconfig\.json\(\d+,\d+\): error TS5101: .*'baseUrl'/,
    negative: /^packages\/app\/src\/index\.ts\(\d+,\d+\): error TS2307: .*'~\/contract'/,
  };
  assert.ok(Object.hasOwn(expected, kind), 'unknown diagnostic');
  const diagnostics = lines.filter(line => /error TS\d+:/.test(line));
  assert.equal(diagnostics.length, 1, 'expected exactly one TypeScript error');
  assert.match(diagnostics[0], expected[kind]);
}

if (require.main === module) {
  const [kind, file] = process.argv.slice(2);
  const text = fs.readFileSync(file, 'utf8');
  verify(kind, text);
  // A second compiler error or an unrelated peer conflict invalidates the run.
  if (kind === 'vue-peer') {
    const unrelated = text.replace('from @vitejs/plugin-vue@4.5.0', 'from other-plugin@4.5.0');
    assert.throws(() => verify(kind, unrelated + '\nnpm error @vitejs/plugin-vue@4.5.0'), /unexpected peer conflict/);
  } else {
    assert.throws(() => verify(kind, text + '\nerror TS9999: unrelated'), /exactly one/);
  }
}
