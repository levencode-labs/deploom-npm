'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { pythonBin, sitePackages } = require('../bin/launch.cjs');
const cli = path.join(__dirname, '../bin/deploom.cjs');
const version = require('../package.json').version;

function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'deploom-installed-diagnostic-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const data = path.join(root, 'data');
  const base = path.join(data, 'DepLoom/public');
  const env = { ...process.env, XDG_DATA_HOME: data, LOCALAPPDATA: data };
  const run = (args, harness) => spawnSync(process.execPath,
    [...(harness ? ['--require', harness] : []), cli, 'diagnose', ...args], { env, encoding: 'utf8' });
  function runtime(v = version, diagnostics = true) {
    const directory = path.join(base, 'versions', v);
    const python = pythonBin(directory);
    fs.mkdirSync(path.dirname(python), { recursive: true });
    fs.writeFileSync(python, '');
    if (diagnostics) {
      const module = path.join(sitePackages(directory), 'deploom_mcp/installed_diagnostics.py');
      fs.mkdirSync(path.dirname(module), { recursive: true });
      fs.writeFileSync(module, '# fixture');
    }
    return python;
  }
  function profile(name, v, pending = false) {
    const dir = path.join(base, 'clients', name);
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, 'active.json'), JSON.stringify({ version: v, skill: 'secret-private-config' }));
    if (pending) fs.writeFileSync(path.join(dir, 'transaction.json'), 'secret-pending-transaction');
  }
  function harness(source) {
    const file = path.join(root, 'preload.cjs');
    fs.writeFileSync(file, source + `
      const fs = require('node:fs');
      for (const name of ['mkdirSync', 'writeFileSync', 'renameSync', 'rmSync', 'unlinkSync']) {
        fs[name] = () => { throw Error('diagnostic mutated the filesystem'); };
      }
      require('node:net').createServer = () => { throw Error('diagnostic acquired a lock'); };
      require('node:https').get = () => { throw Error('diagnostic requested network'); };
    `);
    return file;
  }
  return { root, data, base, env, run, runtime, profile, harness };
}

function successfulProbe(expectedPython, expectedVersion, extra = {}) {
  return `
    const assert = require('node:assert/strict');
    require('node:child_process').execFileSync = (command, args, options) => {
      assert.equal(command, ${JSON.stringify(expectedPython)});
      assert.deepEqual(args.slice(0, 6), ['-I', '-B', '-m', 'deploom_mcp.installed_diagnostics', '--json', '--cli-version']);
      assert.equal(args[6], ${JSON.stringify(version)});
      assert.equal(options.env.DEPLOOM_CLI_VERSION, ${JSON.stringify(expectedVersion)});
      assert.equal(options.stdio[0], 'ignore');
      assert.equal(options.maxBuffer, 65536);
      assert.ok(args.includes('--osv-directory'));
      assert.ok(args.includes('--records-directory'));
      return JSON.stringify({ok:true, schemaVersion:1, kind:'installed-state', readOnly:true,
        authority:'DIAGNOSTIC_ONLY', status:'READY', runtime:{mcpVersion:'0.2.34',coreVersion:'0.1.22',
        status:'READY',loadingSource:'INSTALLED_WHEEL'}, sources:{}, nextActions:[], ...${JSON.stringify(extra)}});
    };`;
}

test('the interpreter slot and last successful refresh stay distinct from selection and a failed attempt', () => {
  const { humanReadable } = require('../bin/diagnose.cjs');
  const input = {
    status: 'READY', cli: {version: '0.2.39'}, selection: {version: '0.2.38', source: 'SELECTED_ACTIVE_PROFILE'},
    runtime: {installedSlot: '0.2.38', platformProfile: 'win-amd64', mcpVersion: '0.2.41'},
    activeProfiles: {}, nextActions: [],
    sources: {knowledgeV4: {status: 'READY', revision: 117, freshness: 'FRESH',
      lastRefresh: {status: 'UNKNOWN', attemptedAt: 200, lastSuccessAt: 100, reason: 'KNOWLEDGE_REFRESH_FAILED',
        observations: {failure: {category: 'TRANSPORT_FAILURE', mechanism: 'HTTP_ERROR', httpStatus: 503}}}}},
  };
  const output = humanReadable(input);
  assert.match(output, /CLI 0\.2\.39; selected runtime 0\.2\.38/);
  assert.match(output, /Interpreter slot 0\.2\.38 on win-amd64/);
  assert.match(output, /knowledgeV4: READY revision 117; FRESH; last refresh UNKNOWN/);
  assert.match(output, /lastSuccessAt: .*100 Unix seconds/);
  assert.match(output, /attemptedAt: .*200 Unix seconds/);
  assert.match(output, /KNOWLEDGE_REFRESH_FAILED/);
  assert.match(output, /HTTP 503/);
  input.sources.knowledgeV4.lastRefresh = {status: 'READY', attemptedAt: 300, lastSuccessAt: 300,
    lastFailureAt: 200, lastFailureReason: 'KNOWLEDGE_REFRESH_FAILED', lastFailureHttpStatus: 503};
  assert.match(humanReadable(input), /Last failure: KNOWLEDGE_REFRESH_FAILED \/ HTTP 503 at .*200 Unix seconds/);
  delete input.runtime.installedSlot;
  delete input.runtime.platformProfile;
  assert.match(humanReadable(input), /Interpreter slot NOT_OBSERVED on NOT_OBSERVED/);
});

test('pinned readers report the verified rollout gap separately from v4 activation or remote state', t => {
  const f = fixture(t);
  const python = f.runtime();
  f.profile('codex', version);
  const run = (revision, signed, schemas, enabled = true) => {
    const probe = successfulProbe(python, version, {
      knowledgeStates:{local:{status:'READY'}}, knowledgePolicy:{cachedKnowledgeEnabled:enabled},
      runtime:{status:'READY', supportedKnowledgeSchemas:schemas},
      sources:{knowledgeV4:{reason:'TYPED_READER_NOT_ACTIVATED'}},
      selectedKnowledgeSnapshot:{status:'READY', revision, schema:3, signatureVerified:signed},
    });
    const result = f.run(['--json'], f.harness(probe));
    assert.equal(result.status, 0, result.stderr);
    return JSON.parse(result.stdout);
  };
  const old = run(92, true, [2,3]);
  assert.deepEqual(old.knowledgeStates.comparison, {reference:'ROLLOUT_BASELINE', referenceRevision:108,
    status:'BEHIND', revisionGap:16, typedReader:'READER_UPGRADE_REQUIRED', publisher:'NOT_CHECKED'});
  assert.deepEqual(old.nextActions.map(x => x.code), ['CHECK_KNOWLEDGE_READER','KNOWLEDGE_BEHIND_BASELINE']);
  const capable = run(108, true, [2,3,4]);
  assert.equal(capable.knowledgeStates.comparison.status, 'AT_BASELINE');
  assert.equal(capable.nextActions[0].code, 'TYPED_READER_NOT_ACTIVATED');
  assert.equal(run(92, false, [2,3]).knowledgeStates.comparison.revisionGap, null);
  const disabled = run(108, true, [2,3,4], false);
  assert.equal(disabled.knowledgeStates.comparison.typedReader, 'DISABLED_BY_POLICY');
  assert.deepEqual(disabled.nextActions, []);
});

test('missing runtime returns structured local status and creates nothing', t => {
  const f = fixture(t);
  const result = f.run(['--json']);
  assert.equal(result.status, 1, result.stderr);
  assert.equal(JSON.parse(result.stdout).runtime.status, 'RUNTIME_UNAVAILABLE');
  assert.equal(fs.existsSync(f.data), false);
});

test('diagnostic invokes only the selected installed runtime with isolation and no writes', t => {
  const f = fixture(t);
  const python = f.runtime();
  f.profile('codex', version, true);
  const pending = path.join(f.base, 'clients/codex/transaction.json');
  const before = fs.readFileSync(pending);
  const result = f.run(['--client', 'codex', '--json'], f.harness(successfulProbe(python, version)));
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(result.stdout);
  assert.equal(report.selection.source, 'SELECTED_ACTIVE_PROFILE');
  assert.equal(report.activeProfiles.codex.pendingTransaction, true);
  assert.equal(report.cli.version, version);
  assert.equal(report.runtime.mcpVersion, '0.2.34');
  assert.equal(report.runtime.loadingSource, 'INSTALLED_WHEEL');
  assert.equal(fs.readFileSync(pending).equals(before), true);
  assert.doesNotMatch(result.stdout, /secret-private-config|secret-pending-transaction/);
});

test('a common active version is selected even when the invoking CLI is newer', t => {
  const f = fixture(t);
  const old = '0.2.29';
  const python = f.runtime(old);
  f.profile('codex', old);
  f.profile('claude', old);
  const result = f.run(['--json'], f.harness(successfulProbe(python, old)));
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(result.stdout);
  assert.equal(report.selection.version, old);
  assert.equal(report.selection.source, 'COMMON_ACTIVE_PROFILE');
  assert.equal(report.cli.version, version);
});

test('different active versions require an explicit profile without inspecting arbitrary config', t => {
  const f = fixture(t);
  f.profile('codex', '0.2.29');
  f.profile('claude', version);
  const result = f.run(['--json'], f.harness(`require('node:child_process').execFileSync = () => { throw Error('unexpected runtime'); };`));
  assert.equal(result.status, 1, result.stderr);
  assert.equal(JSON.parse(result.stdout).runtime.status, 'RUNTIME_SELECTION_REQUIRED');
  assert.doesNotMatch(result.stdout, /secret-private-config/);
});

test('old runtime is explicit and human output gives a concrete next step', t => {
  const f = fixture(t);
  f.runtime(version, false);
  const result = f.run([]);
  assert.equal(result.status, 1);
  assert.match(result.stdout, /RUNTIME_DIAGNOSTIC_UNSUPPORTED/);
  assert.match(result.stdout, /get_installed_state/);
  assert.match(result.stdout, /Project verification is still required/);
  assert.equal(result.stderr, '');
});

test('runtime stderr and malformed output cannot leak credentials', t => {
  const f = fixture(t);
  f.runtime();
  const result = f.run(['--json'], f.harness(`require('node:child_process').execFileSync = () => {
    throw Object.assign(new Error('credential-should-not-leak'), {status:2, stdout:'credential-should-not-leak', stderr:'secret'});
  };`));
  assert.equal(result.status, 1);
  assert.equal(JSON.parse(result.stdout).runtime.status, 'RUNTIME_DIAGNOSTIC_INVALID');
  assert.doesNotMatch(result.stdout + result.stderr, /credential-should-not-leak|secret/);
});

test('invalid arguments never initialize a runtime', t => {
  const f = fixture(t);
  const result = f.run(['--client', 'unknown']);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Usage: deploom diagnose/);
  assert.equal(fs.existsSync(f.data), false);
});

test('one exact diagnostic query is forwarded as argv with no implicit refresh', t => {
  const f = fixture(t);
  const python = f.runtime();
  const probe = successfulProbe(python, version).replace('return JSON.stringify', `
    assert.deepEqual(args.slice(-8), ['--package', 'react-dom', '--from-version', '18.2.0',
      '--to-version', '18.3.1', '--manager', 'npm']);
    return JSON.stringify`);
  const result = f.run(['--json', '--package', 'react-dom', '--from-version', '18.2.0',
    '--to-version', '18.3.1', '--manager', 'npm'], f.harness(probe));
  assert.equal(result.status, 0, result.stderr);
  assert.equal(JSON.parse(result.stdout).readOnly, true);
});

test('partial diagnostic queries are rejected before selecting any runtime', t => {
  const f = fixture(t);
  const result = f.run(['--package', 'react']);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /together/);
  assert.equal(fs.existsSync(f.data), false);
});

test('human output preserves independent source axes and the original HTTP status', () => {
  const { humanReadable } = require('../bin/diagnose.cjs');
  const report = { status: 'PARTIAL', cli: {version}, selection: {version, source:'COMMON_ACTIVE_PROFILE'},
    runtime: {mcpVersion:'0.2.35', coreVersion:'0.1.23', loadingSource:'INSTALLED_WHEEL',
      skill:{status:'MATCHES_RELEASE_INVENTORY',contractVersion:'2.0.33'}}, activeProfiles:{}, nextActions:[],
    sources:{knowledgeV3:{status:'UNKNOWN',freshness:'EXPIRED',revision:99,
      dimensions:{signature:'VERIFIED',freshness:'EXPIRED',completeness:'COMPLETE',scope:'ADVISORY_ONLY',
        signatureScope:'SIGNED_INDEX',publicationSignature:'VERIFIED'},
      issuedAt:1796800000,expiresAt:1797404800,
      coverage:{packages:7,declaredManagers:['npm','yarn'],evidenceLevels:{behavior:3},
        nativePlatformCoverage:'NOT_INFERRED',browserCoverage:'NOT_INFERRED',recipientVerification:'REQUIRED'},
      diagnosis:{explanation:'The authenticated publication window has expired.'},
      lastRefresh:{status:'UNKNOWN', observations:{events:[{httpStatus:200}],
        failure:{category:'TRANSPORT_FAILURE',mechanism:'HTTP_ERROR',httpStatus:503}}}}},
    knowledgeQuery:{diagnosis:{code:'VERIFIED_NO_MATCH',explanation:'The queried edition has no matching record.',
      nextAction:'Verify the transition on the receiving project.'}}};
  const text = humanReadable(report);
  assert.match(text, /Signature VERIFIED; freshness EXPIRED; completeness COMPLETE/);
  assert.match(text, /HTTP 503/);
  assert.doesNotMatch(text, /304/);
  assert.match(text, /VERIFIED_NO_MATCH/);
  assert.match(text, /client activation NOT_OBSERVED/);
  assert.match(text, /publication signature VERIFIED/);
  assert.match(text, /1796800000 Unix seconds/);
  assert.match(text, /1797404800 Unix seconds/);
  assert.match(text, /Coverage: 7 packages; declared managers npm, yarn/);
  assert.match(text, /Native platform coverage NOT_INFERRED; browser coverage NOT_INFERRED/);
  assert.match(text, /Next: Verify the transition on the receiving project/);
});


test('packaged release pins are passed to the installed diagnostic when available', t => {
  const f = fixture(t);
  const python = f.runtime();
  const pkg = path.join(f.root, 'package');
  fs.mkdirSync(pkg);
  fs.writeFileSync(path.join(pkg, 'package.json'), JSON.stringify({ version }));
  fs.writeFileSync(path.join(pkg, 'runtime-manifest.json'), JSON.stringify({
    schema: 1, cliVersion: version, mcpVersion: '0.2.34', coreRevision: 'a'.repeat(40), mcpWheelSha256: 'c'.repeat(64) }));
  const source = successfulProbe(python, version).replace("return JSON.stringify", `
    assert.equal(args[args.indexOf('--expected-mcp-version') + 1], '0.2.34');
    assert.equal(args[args.indexOf('--expected-core-revision') + 1], 'a'.repeat(40));
    return JSON.stringify`);
  const harness = f.harness(source);
  const module = path.join(__dirname, '../bin/diagnose.cjs');
  const runner = `const value = require(${JSON.stringify(module)}).installedState({
    pkg:${JSON.stringify(pkg)},base:${JSON.stringify(f.base)},args:['--json']});
    console.log(JSON.stringify(value.report)); process.exitCode=value.exitCode;`;
  const result = spawnSync(process.execPath, ['--require', harness, '-e', runner], { env: f.env, encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  assert.equal(JSON.parse(result.stdout).expectedRelease.source, 'PACKAGED_RUNTIME_MANIFEST');
  assert.equal(JSON.parse(result.stdout).expectedRelease.coreRevision, 'a'.repeat(40));
  assert.equal(JSON.parse(result.stdout).runtime.expectedPins.wheel, 'NOT_OBSERVED');
});

test('cache-only mode keeps verified local knowledge enabled and preserves explicit host disable', () => {
  const { runtimeEnvironment } = require('../bin/launch.cjs');
  const initial = { DEPLOOM_MCP_LOCAL_CACHE_ONLY: '1' };
  const selected = runtimeEnvironment('/unused/readonly-base', version, initial);
  assert.equal(selected.DEPLOOM_MCP_LOCAL_CACHE_ONLY, '1');
  assert.equal(selected.DEPLOOM_MCP_MIGRATION_OFFLINE, '1');
  assert.equal(selected.DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE, undefined,
    'cache-only must block network without also disabling verified cached knowledge');
  assert.deepEqual(initial, { DEPLOOM_MCP_LOCAL_CACHE_ONLY: '1' });
  const restricted = runtimeEnvironment('/unused/readonly-base', version,
    { ...initial, DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE: '1' });
  assert.equal(restricted.DEPLOOM_MCP_DISABLE_EXTERNAL_EVIDENCE, '1');
});


test('an observed wheel archive digest must match the packaged expected digest', t => {
  const f = fixture(t);
  const python = f.runtime();
  const pkg = path.join(f.root, 'package');
  fs.mkdirSync(pkg);
  fs.writeFileSync(path.join(pkg, 'package.json'), JSON.stringify({ version }));
  fs.writeFileSync(path.join(pkg, 'runtime-manifest.json'), JSON.stringify({ schema: 1, cliVersion: version,
    mcpVersion: '0.2.34', coreRevision: 'a'.repeat(40), mcpWheelSha256: 'a'.repeat(64) }));
  const source = successfulProbe(python, version).replace("loadingSource:'INSTALLED_WHEEL'",
    "loadingSource:'INSTALLED_WHEEL',installOrigin:{archiveSha256:'b'.repeat(64)}");
  const module = path.join(__dirname, '../bin/diagnose.cjs');
  const runner = `const value = require(${JSON.stringify(module)}).installedState({
    pkg:${JSON.stringify(pkg)},base:${JSON.stringify(f.base)},args:['--json']});
    console.log(JSON.stringify(value.report)); process.exitCode=value.exitCode;`;
  const result = spawnSync(process.execPath, ['--require', f.harness(source), '-e', runner], { env: f.env, encoding: 'utf8' });
  assert.equal(result.status, 2, result.stderr);
  const report = JSON.parse(result.stdout);
  assert.equal(report.runtime.expectedPins.wheel, 'MISMATCH');
  assert.equal(report.status, 'INCOMPATIBLE');
  assert.ok(report.runtime.reasons.includes('CLI_MCP_WHEEL_DIGEST_MISMATCH'));
});


test('malformed packaged wheel hash is not silently treated as an absent expected pin', t => {
  const f = fixture(t);
  f.runtime();
  const pkg = path.join(f.root, 'package');
  fs.mkdirSync(pkg);
  fs.writeFileSync(path.join(pkg, 'package.json'), JSON.stringify({ version }));
  fs.writeFileSync(path.join(pkg, 'runtime-manifest.json'), JSON.stringify({ schema: 1, cliVersion: version,
    mcpVersion: '0.2.34', coreRevision: 'a'.repeat(40), mcpWheelSha256: 'invalid-secret-hash' }));
  const module = path.join(__dirname, '../bin/diagnose.cjs');
  const runner = `const value = require(${JSON.stringify(module)}).installedState({
    pkg:${JSON.stringify(pkg)},base:${JSON.stringify(f.base)},args:['--json']});
    console.log(JSON.stringify(value.report)); process.exitCode=value.exitCode;`;
  const harness = f.harness("require('node:child_process').execFileSync = () => { throw Error('unexpected runtime'); };");
  const result = spawnSync(process.execPath, ['--require', harness, '-e', runner], { env: f.env, encoding: 'utf8' });
  assert.equal(result.status, 1, result.stderr);
  assert.equal(JSON.parse(result.stdout).runtime.status, 'PACKAGED_RELEASE_METADATA_INVALID');
  assert.doesNotMatch(result.stdout + result.stderr, /invalid-secret-hash/);
});

function posixLockedDiagnostic(f, lock, source) {
  const pkg = path.join(f.root, 'posix-package');
  fs.mkdirSync(path.join(pkg, 'bin'), { recursive: true });
  fs.writeFileSync(path.join(pkg, 'package.json'), JSON.stringify({ version }));
  fs.writeFileSync(path.join(pkg, 'bin/posix-requirements.txt'), lock);
  const module = path.join(__dirname, '../bin/diagnose.cjs');
  const runner = `const value = require(${JSON.stringify(module)}).installedState({
    pkg:${JSON.stringify(pkg)},base:${JSON.stringify(f.base)},args:['--json']});
    console.log(JSON.stringify(value.report)); process.exitCode=value.exitCode;`;
  return spawnSync(process.execPath, ['--require', f.harness(source), '-e', runner], { env: f.env, encoding: 'utf8' });
}

const posixLock = 'deploom-mcp @ https://github.com/levencode-labs/deploom-mcp/releases/download/v0.2.34/deploom_mcp-0.2.34-py3-none-any.whl --hash=sha256:';

test('POSIX lock checks the observed wheel digest just like the Windows manifest', async t => {
  for (const [digest, expected] of [['a'.repeat(64), 'MATCH'], ['b'.repeat(64), 'MISMATCH']]) {
    await t.test(expected, t => {
      const f = fixture(t);
      const python = f.runtime();
      const source = successfulProbe(python, version).replace("loadingSource:'INSTALLED_WHEEL'",
        `loadingSource:'INSTALLED_WHEEL',installOrigin:{archiveSha256:${JSON.stringify(digest)}}`);
      const result = posixLockedDiagnostic(f, posixLock + 'a'.repeat(64) + '\n', source);
      const report = JSON.parse(result.stdout);
      assert.equal(report.expectedRelease.source, 'PACKAGED_MCP_LOCK');
      assert.equal(report.runtime.expectedPins.wheel, expected);
      assert.equal(result.status, expected === 'MATCH' ? 0 : 2, result.stderr);
      if (expected === 'MISMATCH') assert.equal(report.status, 'INCOMPATIBLE');
    });
  }
});

test('malformed, missing and duplicate MCP entries fail closed in a present POSIX lock', async t => {
  for (const lock of [posixLock + 'invalid-private-value\n', '# no MCP entry\n',
    (posixLock + 'a'.repeat(64) + '\n').repeat(2)]) {
    await t.test('reject invalid lock', t => {
      const f = fixture(t);
      f.runtime();
      const result = posixLockedDiagnostic(f, lock,
        "require('node:child_process').execFileSync = () => { throw Error('unexpected runtime'); };");
      assert.equal(result.status, 1, result.stderr);
      assert.equal(JSON.parse(result.stdout).runtime.status, 'PACKAGED_RELEASE_METADATA_INVALID');
      assert.doesNotMatch(result.stdout + result.stderr, /invalid-private-value/);
    });
  }
});
