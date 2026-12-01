'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');

for (const signal of ['SIGINT', 'SIGTERM']) {
  test(`launcher forwards ${signal}, waits for its runtime and removes the lease`, {
    skip: process.platform === 'win32', timeout: 10000,
  }, async t => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'deploom-launch-stop-'));
    const profile = path.join(root, 'clients', 'codex');
    fs.mkdirSync(profile, { recursive: true });
    const launcher = path.join(profile, 'launch.cjs');
    fs.copyFileSync(path.join(__dirname, '../bin/launch.cjs'), launcher);
    fs.writeFileSync(path.join(profile, 'active.json'), JSON.stringify({ version: '0.2.31' }));
    const python = path.join(root, 'versions', '0.2.31', 'bin', 'python3.13');
    fs.mkdirSync(path.dirname(python), { recursive: true });
    const stopped = path.join(root, 'stopped.json');
    fs.writeFileSync(python, `#!${process.execPath}\n
      for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => {
        require('node:fs').writeFileSync(${JSON.stringify(stopped)}, JSON.stringify({ signal }));
        process.exit(0);
      });
      console.log(JSON.stringify({ pid: process.pid }));
      setInterval(() => {}, 1000);
    `, { mode: 0o700 });
    const child = spawn(process.execPath, [launcher], { stdio: ['ignore', 'pipe', 'pipe'] });
    const exited = new Promise((resolve, reject) => {
      child.once('error', reject);
      child.once('exit', (code, signal) => resolve({ code, signal }));
    });
    let runtimePid;
    t.after(() => {
      child.kill('SIGKILL');
      if (runtimePid) { try { process.kill(runtimePid, 'SIGKILL'); } catch {} }
      fs.rmSync(root, { recursive: true, force: true });
    });
    let stderr = '';
    child.stderr.on('data', data => { stderr += data; });
    runtimePid = await new Promise((resolve, reject) => {
      let output = '';
      child.stdout.on('data', data => {
        output += data;
        if (output.includes('\n')) resolve(JSON.parse(output.split('\n')[0]).pid);
      });
      child.once('exit', () => reject(Error('Runtime did not start: ' + stderr)));
    });
    const lease = path.join(root, 'running', '0.2.31', String(runtimePid));
    assert.ok(fs.existsSync(lease));
    child.kill(signal);
    const result = await exited;
    assert.deepEqual(result, { code: 128 + os.constants.signals[signal], signal: null }, stderr);
    assert.deepEqual(JSON.parse(fs.readFileSync(stopped)), { signal });
    assert.equal(fs.existsSync(lease), false);
    assert.throws(() => process.kill(runtimePid, 0), { code: 'ESRCH' });
  });
}

test('launcher force-stops a runtime that ignores a forwarded shutdown signal', {
  skip: process.platform === 'win32', timeout: 12000,
}, async t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'deploom-launch-stubborn-'));
  const profile = path.join(root, 'clients', 'codex');
  fs.mkdirSync(profile, { recursive: true });
  const launcher = path.join(profile, 'launch.cjs');
  fs.copyFileSync(path.join(__dirname, '../bin/launch.cjs'), launcher);
  fs.writeFileSync(path.join(profile, 'active.json'), JSON.stringify({ version: '0.2.31' }));
  const python = path.join(root, 'versions', '0.2.31', 'bin', 'python3.13');
  fs.mkdirSync(path.dirname(python), { recursive: true });
  const received = path.join(root, 'received.json');
  fs.writeFileSync(python, `#!${process.execPath}\n
    process.on('SIGTERM', () => {
      require('node:fs').writeFileSync(${JSON.stringify(received)}, JSON.stringify({ signal: 'SIGTERM' }));
    });
    console.log(JSON.stringify({ pid: process.pid }));
    setInterval(() => {}, 1000);
  `, { mode: 0o700 });
  const child = spawn(process.execPath, [launcher], { stdio: ['ignore', 'pipe', 'pipe'] });
  const exited = new Promise((resolve, reject) => {
    child.once('error', reject);
    child.once('exit', (code, signal) => resolve({ code, signal }));
  });
  let runtimePid;
  t.after(() => {
    child.kill('SIGKILL');
    if (runtimePid) { try { process.kill(runtimePid, 'SIGKILL'); } catch {} }
    fs.rmSync(root, { recursive: true, force: true });
  });
  let stderr = '';
  child.stderr.on('data', data => { stderr += data; });
  runtimePid = await new Promise((resolve, reject) => {
    let output = '';
    child.stdout.on('data', data => {
      output += data;
      if (output.includes('\n')) resolve(JSON.parse(output.split('\n')[0]).pid);
    });
    child.once('exit', () => reject(Error('Runtime did not start: ' + stderr)));
  });
  const lease = path.join(root, 'running', '0.2.31', String(runtimePid));
  assert.ok(fs.existsSync(lease));
  const started = performance.now();
  child.kill('SIGTERM');
  const result = await exited;
  assert.deepEqual(result, { code: 128 + os.constants.signals.SIGTERM, signal: null }, stderr);
  assert.deepEqual(JSON.parse(fs.readFileSync(received)), { signal: 'SIGTERM' });
  assert.ok(performance.now() - started >= 4500, 'runtime receives its shutdown grace period');
  assert.equal(fs.existsSync(lease), false);
  assert.throws(() => process.kill(runtimePid, 0), { code: 'ESRCH' });
});

test('a failed runtime lease registration stops the owned child and removes staging leases', {
  skip: process.platform === 'win32', timeout: 10000,
}, async t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'deploom-launch-lease-'));
  const profile = path.join(root, 'clients', 'codex');
  fs.mkdirSync(profile, { recursive: true });
  const launcher = path.join(profile, 'launch.cjs');
  fs.copyFileSync(path.join(__dirname, '../bin/launch.cjs'), launcher);
  fs.writeFileSync(path.join(profile, 'active.json'), JSON.stringify({ version: '0.2.31' }));
  const python = path.join(root, 'versions', '0.2.31', 'bin', 'python3.13');
  fs.mkdirSync(path.dirname(python), { recursive: true });
  fs.writeFileSync(python, `#!${process.execPath}\nsetInterval(() => {}, 1000);\n`, { mode: 0o700 });
  const pidFile = path.join(root, 'pid.json');
  const preload = path.join(root, 'fail-lease.cjs');
  fs.writeFileSync(preload, `
    const fs = require('node:fs');
    const cp = require('node:child_process');
    const original = cp.spawn;
    cp.spawn = (...args) => {
      const child = original(...args);
      fs.writeFileSync(${JSON.stringify(pidFile)}, JSON.stringify(child.pid));
      return child;
    };
    fs.renameSync = () => { throw Object.assign(Error('lease registration refused'), {code:'EACCES'}); };
  `);
  const child = spawn(process.execPath, ['--require', preload, launcher], { stdio: ['ignore', 'pipe', 'pipe'] });
  t.after(() => {
    child.kill('SIGKILL');
    if (fs.existsSync(pidFile)) { try { process.kill(JSON.parse(fs.readFileSync(pidFile)), 'SIGKILL'); } catch {} }
    fs.rmSync(root, { recursive: true, force: true });
  });
  let stderr = '';
  child.stderr.on('data', data => { stderr += data; });
  const code = await new Promise((resolve, reject) => {
    child.once('error', reject);
    child.once('exit', resolve);
  });
  assert.equal(code, 1, stderr);
  assert.match(stderr, /lease registration refused/);
  const pid = JSON.parse(fs.readFileSync(pidFile));
  assert.throws(() => process.kill(pid, 0), { code: 'ESRCH' });
  assert.deepEqual(fs.readdirSync(path.join(root, 'running', '0.2.31')), []);
});
