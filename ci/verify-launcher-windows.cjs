'use strict';
// Native kernel-ownership acceptance. Uses only an isolated copy of the supplied
// embedded runtime; the actual package is qualified by the adjacent install job.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { spawn, execFileSync } = require('node:child_process');

assert.equal(process.platform, 'win32', 'Run this qualification on native Windows');
assert.equal(process.argv.length, 4, 'Usage: node verify-launcher-windows.cjs <runtime> <receipt.json>');
const source = path.resolve(process.argv[2]);
const destination = path.resolve(process.argv[3]);
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'deploom-win-owner-'));
const repository = path.resolve(__dirname, '..');
const baselineCommit = 'b3b65d20ae8fce2d181486699ae38125d2e18a3f';
const before = execFileSync('git', ['show', `${baselineCommit}:bin/launch.cjs`], { cwd: repository });
const hash = value => createHash('sha256').update(value).digest('hex');
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const children = new Set();
const pids = new Set();
const report = { schema: 1, status: 'running', fixtureOnly: true, platform: process.platform,
  node: process.version, sourceCommit: execFileSync('git', ['rev-parse', 'HEAD'], { cwd: repository, encoding: 'utf8' }).trim(),
  baselineCommit, baselineLauncherSha256: hash(before), launcherSha256: hash(fs.readFileSync(path.join(repository, 'bin/launch.cjs'))),
  guardSha256: hash(fs.readFileSync(path.join(repository, 'bin/windows-runtime-guard.py'))),
  pythonExecutableSha256: hash(fs.readFileSync(path.join(source, 'python.exe'))), cases: [] };

function alive(pid) {
  try { process.kill(pid, 0); return true; }
  catch (error) { if (error.code === 'ESRCH') return false; throw error; }
}
function stop(pid) {
  try { process.kill(pid, 'SIGKILL'); }
  catch (error) { if (error.code !== 'ESRCH') throw error; }
}
function treeState(owned) {
  return Object.fromEntries(['runtime', 'worker', 'grandchild'].map((role, index) =>
    [role, { pid: owned[index], alive: alive(owned[index]) }]));
}
async function until(predicate, message, milliseconds = 8000) {
  const deadline = Date.now() + milliseconds;
  while (Date.now() < deadline) {
    if (predicate()) return;
    await pause(25);
  }
  assert.ok(predicate(), typeof message === 'function' ? message() : message);
}
function started(child) {
  children.add(child);
  return new Promise((resolve, reject) => {
    child.once('spawn', resolve);
    child.once('error', reject);
  });
}
function ended(child) {
  return new Promise((resolve, reject) => {
    child.once('exit', (code, signal) => resolve({ code, signal }));
    child.once('error', reject);
  });
}
function fixture(name, legacy = false) {
  const base = path.join(root, name);
  const profile = path.join(base, 'clients/codex');
  const runtime = path.join(base, 'versions/0.2.31');
  fs.mkdirSync(profile, { recursive: true });
  fs.cpSync(source, runtime, { recursive: true });
  const site = path.join(runtime, 'Lib/site-packages');
  fs.mkdirSync(path.join(site, 'deploom_mcp'), { recursive: true });
  fs.writeFileSync(path.join(site, 'deploom_mcp/__init__.py'), '');
  fs.writeFileSync(path.join(site, 'deploom_mcp/__main__.py'), `
import json, os, subprocess, sys, time
from pathlib import Path
work=Path(os.environ['DEPLOOM_OWNERSHIP_TEST_DIR'])
temporary=work/'runtime.json.tmp'
temporary.write_text(json.dumps({'pid':os.getpid()}))
os.replace(temporary,work/'runtime.json')
subprocess.Popen([sys.executable,'-I','-B','-m','deploom_guard_fixture','worker'],
 stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
 creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW)
reason='stdin-eof'
for line in sys.stdin:
 if line.strip()=='exit':
  reason='explicit-exit'
  break
 print(json.dumps({'reply':line.strip(),'pid':os.getpid()}),flush=True)
temporary=work/'runtime-exit.json.tmp'
temporary.write_text(json.dumps({'pid':os.getpid(),'reason':reason}))
os.replace(temporary,work/'runtime-exit.json')
`);
  fs.writeFileSync(path.join(site, 'deploom_guard_fixture.py'), `
import json, os, subprocess, sys, time
from pathlib import Path
work=Path(os.environ['DEPLOOM_OWNERSHIP_TEST_DIR'])
level=sys.argv[1]
temporary=work/(level+'.json.tmp')
temporary.write_text(json.dumps({'pid':os.getpid()}))
os.replace(temporary,work/(level+'.json'))
if level=='worker':
 subprocess.Popen([sys.executable,'-I','-B','-m','deploom_guard_fixture','grandchild'],
  stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
  creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW)
while True: time.sleep(1)
`);
  fs.writeFileSync(path.join(profile, 'active.json'), JSON.stringify({ version: '0.2.31' }));
  fs.writeFileSync(path.join(profile, 'launch.cjs'), legacy ? before : fs.readFileSync(path.join(repository, 'bin/launch.cjs')));
  fs.copyFileSync(path.join(repository, 'bin/windows-runtime-guard.py'), path.join(profile, 'windows-runtime-guard.py'));
  return { base, profile, runtime };
}
async function launched(item) {
  const child = spawn(process.execPath, [path.join(item.profile, 'launch.cjs')], {
    stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true,
    env: { ...process.env, DEPLOOM_OWNERSHIP_TEST_DIR: item.base },
  });
  let stdout = '', stderr = '';
  child.stdout.on('data', bytes => { stdout += bytes; });
  child.stderr.on('data', bytes => { stderr += bytes; });
  const exit = ended(child);
  await started(child);
  const names = ['runtime', 'worker', 'grandchild'];
  await until(() => names.every(name => fs.existsSync(path.join(item.base, name + '.json'))), () => 'Runtime tree did not start: ' + stderr);
  const owned = names.map(name => JSON.parse(fs.readFileSync(path.join(item.base, name + '.json'))).pid);
  for (const pid of owned) { assert.ok(Number.isInteger(pid) && pid > 0); pids.add(pid); }
  assert.notEqual(owned[0], child.pid, 'The launcher must be separate from Python');
  const lease = path.join(item.base, 'running/0.2.31', String(owned[0]));
  await until(() => fs.existsSync(lease), 'Running lease missing');
  child.stdin.write('stdio-roundtrip\n');
  await until(() => stdout.includes('stdio-roundtrip'), () => 'Inherited MCP stdio did not pass through: ' + stderr);
  const message = JSON.parse(stdout.trim().split(/\r?\n/)[0]);
  assert.deepEqual(message, { reply: 'stdio-roundtrip', pid: owned[0] });
  return { child, exit, owned, lease, stderr: () => stderr };
}

async function main() {
  const control = spawn(path.join(source, 'python.exe'), ['-I', '-B', '-c', 'import time; time.sleep(300)'], { stdio: 'ignore', windowsHide: true });
  await started(control);
  pids.add(control.pid);
  // Reproduce the exact previous launcher's orphan on the same native host.
  const legacyFixture = fixture('legacy-control', true);
  const old = await launched(legacyFixture);
  old.child.kill('SIGKILL');
  await old.exit;
  await pause(200);
  // Node's pipe cleanup may deliver EOF to the direct runtime. The ownership
  // defect is the independently running worker and grandchild, even when that
  // runtime exits normally. Retain the actual state before any assertion.
  const legacyState = treeState(old.owned);
  const exitFile = path.join(legacyFixture.base, 'runtime-exit.json');
  const legacyCase = { id: 'legacy-hard-parent-stop', expected: 'worker-and-grandchild-orphans',
    observed: legacyState, runtimeExit: fs.existsSync(exitFile) ? JSON.parse(fs.readFileSync(exitFile)) : null,
    ownedProcessesSurvived: Object.values(legacyState).filter(item => item.alive).length };
  report.cases.push(legacyCase);
  assert.ok(legacyState.worker.alive && legacyState.grandchild.alive,
    'Legacy worker and grandchild orphan control did not reproduce: ' + JSON.stringify(legacyState));
  assert.ok(alive(control.pid), 'The unrelated control exited during the legacy check');
  legacyCase.status = 'passed';
  for (const pid of [...old.owned].reverse()) stop(pid);
  await until(() => old.owned.every(pid => !alive(pid)), 'Legacy fixture cleanup failed');

  const guarded = await launched(fixture('guarded-hard-stop'));
  const hardCase = { id: 'hard-parent-stop', expected: 'all-owned-stopped', status: 'running' };
  report.cases.push(hardCase);
  guarded.child.kill('SIGKILL');
  await guarded.exit;
  await until(() => {
    hardCase.observed = treeState(guarded.owned);
    return Object.values(hardCase.observed).every(item => !item.alive);
  }, () => 'A guarded descendant survived TerminateProcess: ' + JSON.stringify(hardCase.observed));
  assert.ok(alive(control.pid), 'Ownership escaped into an unrelated process');
  // Abrupt Node death cannot execute its JS unlink handler. The dead-PID lease
  // remains conservative GC input and is distinct from a live orphan.
  assert.ok(fs.existsSync(guarded.lease));
  Object.assign(hardCase, { status: 'passed', ownedProcessesStopped: guarded.owned.length,
    unrelatedProcessSurvived: true, deadPidLeaseRetained: true, stdioRoundtrip: true });

  const graceful = await launched(fixture('guarded-normal-exit'));
  graceful.child.stdin.end('exit\n');
  const result = await graceful.exit;
  assert.equal(result.code, 0, graceful.stderr());
  await until(() => graceful.owned.every(pid => !alive(pid)), 'A descendant survived normal runtime exit');
  assert.equal(fs.existsSync(graceful.lease), false);
  assert.ok(alive(control.pid));
  report.cases.push({ id: 'normal-runtime-exit', expected: 'pass', ownedProcessesStopped: graceful.owned.length,
    leaseRemoved: true, unrelatedProcessSurvived: true, stdioRoundtrip: true });

  let refused = false;
  try {
    execFileSync(path.join(source, 'python.exe'), ['-I', '-B', path.join(repository, 'bin/windows-runtime-guard.py'), String(control.pid)],
      { encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'], timeout: 5000 });
  } catch (error) {
    assert.notEqual(error.status, 0);
    assert.match(error.stderr, /WINDOWS_RUNTIME_PARENT_IDENTITY_CHANGED/);
    refused = true;
  }
  assert.equal(refused, true, 'An unrelated PID was accepted as owner');
  assert.ok(alive(control.pid));
  report.cases.push({ id: 'unrelated-parent-refused', expected: 'pass', unrelatedProcessSurvived: true });
  report.status = 'passed';
}

main().catch(error => {
  report.status = 'failed'; report.error = { name: error.name, message: error.message };
  console.error(error); process.exitCode = 1;
}).finally(async () => {
  for (const child of children) { if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL'); }
  for (const pid of pids) { if (alive(pid)) stop(pid); }
  await pause(100);
  report.completedAt = new Date().toISOString();
  fs.mkdirSync(path.dirname(destination), { recursive: true });
  fs.writeFileSync(destination, JSON.stringify(report, null, 2) + '\n');
  fs.rmSync(root, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
  console.log(JSON.stringify({ status: report.status, cases: report.cases.length, receipt: destination }));
});
