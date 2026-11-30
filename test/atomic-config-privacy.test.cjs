'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { writeAtomic } = require('../bin/launch.cjs');

function fixture(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'deploom-config-privacy-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
}
const mode = file => fs.statSync(file).mode & 0o777;
const posix = { skip: process.platform === 'win32' };
function withUmask(mask, action) {
  const previous = process.umask(mask);
  try { return action(); } finally { process.umask(previous); }
}

test('updating a private client config preserves its restrictive permissions', posix, t => {
  const dir = fixture(t);
  fs.chmodSync(dir, 0o755);
  const file = path.join(dir, 'config.toml');
  fs.writeFileSync(file, 'token = "synthetic-before"\n', { mode: 0o600 });
  withUmask(0o022, () => writeAtomic(file, 'token = "synthetic-after"\n'));
  assert.equal(mode(file), 0o600);
  assert.equal(fs.readFileSync(file, 'utf8'), 'token = "synthetic-after"\n');
  assert.deepEqual(fs.readdirSync(dir), ['config.toml']);
});

test('replacement preserves the existing sharing policy with a different process umask', posix, t => {
  const dir = fixture(t);
  const file = path.join(dir, 'opencode.jsonc');
  fs.writeFileSync(file, '{}');
  fs.chmodSync(file, 0o640);
  withUmask(0o077, () => writeAtomic(file, '{"mcp":{}}'));
  assert.equal(mode(file), 0o640);
  assert.equal(fs.readFileSync(file, 'utf8'), '{"mcp":{}}');
});

test('new config and rollback journal are private even in an existing shared parent', posix, t => {
  const dir = fixture(t);
  fs.chmodSync(dir, 0o755);
  for (const name of ['config.toml', 'transaction.json']) {
    const file = path.join(dir, name);
    withUmask(0o000, () => writeAtomic(file, JSON.stringify({ before: 'synthetic-secret', after: 'updated' })));
    assert.equal(mode(file), 0o600, name);
    assert.equal(JSON.parse(fs.readFileSync(file, 'utf8')).before, 'synthetic-secret');
  }
});

test('new profile directories are private without changing an existing parent', posix, t => {
  const dir = fixture(t);
  fs.chmodSync(dir, 0o755);
  const profile = path.join(dir, 'clients', 'codex');
  withUmask(0o000, () => writeAtomic(path.join(profile, 'transaction.json'), '{}'));
  assert.equal(mode(dir), 0o755);
  assert.equal(mode(path.join(dir, 'clients')), 0o700);
  assert.equal(mode(profile), 0o700);
});

test('failed atomic replacement retains the original config and removes staging bytes', t => {
  const dir = fixture(t);
  const file = path.join(dir, 'config.toml');
  fs.writeFileSync(file, 'original', { mode: 0o600 });
  const rename = fs.renameSync;
  fs.renameSync = (source, target) => {
    if (target === file) throw Object.assign(Error('synthetic rename failure'), { code: 'EACCES' });
    return rename(source, target);
  };
  try { assert.throws(() => writeAtomic(file, 'replacement'), /synthetic rename failure/); }
  finally { fs.renameSync = rename; }
  assert.equal(fs.readFileSync(file, 'utf8'), 'original');
  assert.deepEqual(fs.readdirSync(dir), ['config.toml']);
});
