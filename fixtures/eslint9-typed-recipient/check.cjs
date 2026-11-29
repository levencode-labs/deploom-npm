'use strict';
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const parser = '@typescript-eslint/parser';
const plugin = '@typescript-eslint/eslint-plugin';
const rule = '@typescript-eslint/no-floating-promises';
const env = { ...process.env };
delete env.ESLINT_USE_FLAT_CONFIG;

function run(nodeArguments, cwd, expected) {
  const result = spawnSync(process.execPath, nodeArguments, { cwd, env, encoding: 'utf8', timeout: 90000 });
  if (result.error) throw result.error;
  assert.equal(result.status, expected, result.stdout + result.stderr);
  return result;
}

function eslint(cwd, name, expected) {
  return run([path.join(cwd, 'node_modules/eslint/bin/eslint.js'), '--format', 'json', name], cwd, expected);
}

function writeFixture(cwd) {
  fs.writeFileSync(path.join(cwd, 'tsconfig.json'), JSON.stringify({
    compilerOptions: { target: 'ES2022', strict: true, noEmit: true }, include: ['*.ts'],
  }), { flag: 'wx' });
  fs.writeFileSync(path.join(cwd, 'good.ts'), 'void Promise.resolve(1);\n', { flag: 'wx' });
  fs.writeFileSync(path.join(cwd, 'bad.ts'), 'Promise.resolve(1);\n', { flag: 'wx' });
  fs.writeFileSync(path.join(cwd, '.eslintrc.cjs'), "module.exports={root:true,parser:'" + parser + "',plugins:['@typescript-eslint']," +
    "parserOptions:{project:'./tsconfig.json',tsconfigRootDir:__dirname},rules:{'" + rule + "':'error'}};\n", { flag: 'wx' });
}

function diagnostics(result) {
  return JSON.parse(result.stdout).flatMap(file => file.messages.map(({ruleId, messageId, severity, line, column, fatal}) =>
    ({ruleId, messageId, severity, line, column, fatal: fatal ?? false})));
}

const report = {};
for (const profile of ['before', 'after']) {
  const cwd = path.join(__dirname, profile);
  writeFixture(cwd);
  const lock = fs.readFileSync(path.join(cwd, 'package-lock.json'));
  const installed = ['eslint', parser, plugin, 'typescript'].map(name => {
    const manifest = require(path.join(cwd, 'node_modules', name, 'package.json'));
    const row = JSON.parse(lock).packages['node_modules/' + name];
    assert.equal(manifest.version, row.version);
    assert.match(row.integrity, /^sha512-/);
    return {name, version: manifest.version, artifactIntegrity: row.integrity};
  });
  if (profile === 'after') {
    const held = eslint(cwd, 'good.ts', 2);
    assert.match(held.stderr, /couldn't find an eslint\.config/i);
    fs.writeFileSync(path.join(cwd, 'eslint.config.cjs'),
      "const parser=require('" + parser + "'),plugin=require('" + plugin + "');" +
      "module.exports=[{files:['**/*.ts'],languageOptions:{parser,parserOptions:{project:'./tsconfig.json',tsconfigRootDir:__dirname}}," +
      "plugins:{'@typescript-eslint':plugin},rules:{'" + rule + "':'error'}}];\n", { flag: 'wx' });
    report.heldExit = held.status;
  }
  const valid = diagnostics(eslint(cwd, 'good.ts', 0));
  const invalid = diagnostics(eslint(cwd, 'bad.ts', 1));
  assert.deepEqual(valid, []);
  assert.equal(invalid.length, 1);
  assert.equal(invalid[0].ruleId, rule);
  assert.equal(invalid[0].fatal, false);
  report[profile] = { installed, lockSha256: createHash('sha256').update(lock).digest('hex'), valid, invalid };
}
assert.deepEqual(report.after.invalid, report.before.invalid);

const scratch = fs.mkdtempSync(path.join(os.tmpdir(), 'deploom-eslint-peer-'));
try {
  const manifest = JSON.parse(fs.readFileSync(path.join(__dirname, 'before/package.json')));
  manifest.devDependencies.eslint = report.after.installed[0].version;
  fs.writeFileSync(path.join(scratch, 'package.json'), JSON.stringify(manifest));
  assert(process.env.FIXTURE_NPM_CLI, 'supply the pinned npm CLI');
  const failed = run([process.env.FIXTURE_NPM_CLI, 'install', '--package-lock-only', '--strict-peer-deps', '--engine-strict',
    '--ignore-scripts', '--no-fund', '--no-audit'], scratch, 1);
  assert.match(failed.stderr, /ERESOLVE/);
  assert.match(failed.stderr, /@typescript-eslint\/(parser|eslint-plugin)/);
  report.heldPeer = 'ERESOLVE';
} finally { fs.rmSync(scratch, {recursive: true, force: true}); }
async function verifyArchives() {
  for (const profile of ['before', 'after']) {
    const cwd = path.join(__dirname, profile);
    const lock = JSON.parse(fs.readFileSync(path.join(cwd, 'package-lock.json')));
    for (const pkg of report[profile].installed) {
      const row = lock.packages['node_modules/' + pkg.name];
      const url = new URL(row.resolved);
      assert.equal(url.origin, 'https://registry.npmjs.org');
      const res = await fetch(url, {redirect: 'error', signal: AbortSignal.timeout(45000)});
      assert.equal(res.status, 200);
      let bytes = 0;
      const sha256 = createHash('sha256');
      const sha512 = createHash('sha512');
      for await (const part of res.body) {
        bytes += part.length;
        assert(bytes < 16 * 1024 * 1024);
        sha256.update(part);
        sha512.update(part);
      }
      assert(bytes > 0);
      assert.equal('sha512-' + sha512.digest('base64'), pkg.artifactIntegrity);
      Object.assign(pkg, {bytes, sha256: sha256.digest('hex')});
    }
  }
  fs.writeFileSync(process.argv[2], JSON.stringify(report, null, 2) + '\n', {flag: 'wx'});
}
verifyArchives().catch(error => { console.error(error); process.exitCode = 1; });
