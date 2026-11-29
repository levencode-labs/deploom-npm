'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { admit } = require('../bin/select-platform.cjs');

function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'deploom-selector-'));
  t.after(() => fs.rmSync(root, { recursive: true }));
  const pkg = '@levencode/deploom-linux-arm64';
  const platform = path.join(root, 'node_modules', ...pkg.split('/'));
  fs.mkdirSync(path.join(platform, 'bin'), { recursive: true });
  const json = (name, value) => fs.writeFileSync(name, JSON.stringify(value));
  json(path.join(root, 'package.json'), { version: '1.2.3', optionalDependencies: { [pkg]: '1.2.3' } });
  const files = { 'bin/deploom.cjs': 'console.log("verified");', 'posix-offline.json': '{}' };
  json(path.join(root, 'platform-pins.json'), { 'linux-arm64': { package: pkg,
    files: Object.fromEntries(Object.entries(files).map(([name, content]) => {
      fs.writeFileSync(path.join(platform, name), content);
      return [name, crypto.createHash('sha256').update(content).digest('hex')];
    })) } });
  const manifest = (version, osName = 'linux') => json(path.join(platform, 'package.json'),
    { name: pkg, version, os: [osName], cpu: ['arm64'] });
  return { root, platform, manifest };
}

test('does not load missing, wrongly bound or altered platform packages', t => {
  const { root, platform, manifest } = fixture(t);
  assert.throws(() => admit(root, 'win32', 'arm64'), /Unsupported DepLoom platform/);
  assert.throws(() => admit(root, 'linux', 'arm64'), /platform package is missing/);
  manifest('9.9.9');
  assert.throws(() => admit(root, 'linux', 'arm64'), /package identity mismatch/);
  manifest('1.2.3', 'darwin');
  assert.throws(() => admit(root, 'linux', 'arm64'), /package identity mismatch/);
  manifest('1.2.3');
  const main = path.join(platform, 'bin', 'deploom.cjs');
  assert.equal(admit(root, 'linux', 'arm64'), main);
  fs.appendFileSync(main, '\n// changed');
  assert.throws(() => admit(root, 'linux', 'arm64'), /file digest mismatch/);
});
