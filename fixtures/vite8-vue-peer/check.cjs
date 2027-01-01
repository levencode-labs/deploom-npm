const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');

const smoke = `
  import assert from 'node:assert/strict';
  import { unlinkSync, writeFileSync } from 'node:fs';
  import { join } from 'node:path';
  import vue from '@vitejs/plugin-vue';
  import { build } from 'vite';

  const name = 'Component-' + process.pid + '.vue';
  const entry = join(process.cwd(), name);
  writeFileSync(entry, '<template><main>deploom-vue-component</main></template>', { flag: 'wx' });
  try {
    const result = await build({
      configFile: false,
      logLevel: 'silent',
      plugins: [vue()],
      build: {
        write: false,
        lib: { entry, formats: ['es'] },
      },
    });
    assert.ok(result.some(bundle => bundle.output.some(
      item => item.type === 'chunk' && item.code.includes('deploom-vue-component'),
    )));
  } finally {
    unlinkSync(entry);
  }
`;

const flags = [
  'install', '--package-lock-only', '--ignore-scripts', '--no-audit', '--no-fund',
  '--engine-strict', '--strict-peer-deps',
];
const windows = process.platform === 'win32';
const executable = windows ? process.env.ComSpec || 'cmd.exe' : 'npm';
const args = windows ? ['/d', '/c', 'npm.cmd', ...flags] : flags;
const held = spawnSync(executable, args, {
  cwd: join(__dirname, 'held'),
  encoding: 'utf8',
  timeout: 45000,
});
if (held.error) throw held.error;
assert.equal(held.status, 1, held.stdout + held.stderr);
function checkConflict(stderr) {
  const errors = stderr.split(/\r?\n/).filter(line => /^npm (?:error|ERR!) /.test(line))
    .map(line => line.replace(/^npm (?:error|ERR!) /, ''));
  assert.ok(errors.includes('code ERESOLVE'));
  assert.ok(errors.includes('Found: vite@8.3.8'));
  const index = errors.indexOf('Could not resolve dependency:');
  assert.ok(index >= 0);
  assert.equal(errors[index + 1], 'peer vite@"^4.0.0 || ^5.0.0" from @vitejs/plugin-vue@4.5.0');
}
checkConflict(held.stderr);
const unrelated = held.stderr.replace('from @vitejs/plugin-vue@4.5.0', 'from other-plugin@4.5.0');
assert.throws(() => checkConflict(unrelated), assert.AssertionError);

for (const [stage, vite, plugin] of [
  ['before', '5.0.10', '4.5.0'],
  ['after', '8.3.8', '6.0.7'],
]) {
  const cwd = join(__dirname, stage);
  for (const [pkg, version] of Object.entries({ vite, '@vitejs/plugin-vue': plugin, vue: '3.3.8' })) {
    const manifest = join(cwd, 'node_modules', pkg, 'package.json');
    const actual = JSON.parse(readFileSync(manifest, 'utf8'));
    const lock = JSON.parse(readFileSync(join(cwd, 'package-lock.json'), 'utf8'));
    assert.equal(actual.name, pkg);
    assert.equal(actual.version, version, pkg);
    assert.equal(lock.packages['node_modules/' + pkg].version, version, pkg);
  }
  const result = spawnSync(process.execPath, ['--input-type=module', '-e', smoke], {
    cwd, encoding: 'utf8', timeout: 30000,
  });
  if (result.error) throw result.error;
  assert.equal(result.status, 0, result.stdout + result.stderr);
}
console.log('Vue SFC builds with both the baseline pair and Vite 8 with a compatible Vue plugin.');
