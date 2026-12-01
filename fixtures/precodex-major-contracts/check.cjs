'use strict';
const { spawnSync } = require('node:child_process');
const { assert, fs, path, root, sha256, arm } = require('./common.cjs');
const manifest = require('./cases.json');
// Literal claim and control identities are checked here as well as in the
// separate executable consumers, preserving the existing v2 source verifier.
const contracts = {
  angular: ['@angular/core', '21.2.17', '22.2.3', 'wrong-provider-builds-but-changes-visible-result'],
  babel: ['@babel/core', '7.0.0', '8.0.0', 'missing-consumer-transform'],
  i18next: ['react-i18next', '16.5.8', '17.0.13', 'missing-resource-falls-back'],
  'jest-dom': ['@testing-library/jest-dom', '5.17.0', '6.1.5', 'wrong-DOM-content-fails-real-Jest'],
  'testing-library': ['@testing-library/react', '15.0.7', '16.3.3', 'missing-DOM-peer'],
  typescript: ['typescript', '6.0.2', '7.0.2', 'failed-typecheck-cannot-reuse-stale-output'],
  'vite-react': ['@vitejs/plugin-react', '5.1.2', '6.0.1', 'Babel-filter-excluding-consumer-loses-transform-in-dev-and-build'],
  vue: ['vue', '2.7.16', '3.5.45', 'missing-event-mutation-does-not-increment'],
  webpack: ['webpack', '4.38.0', '5.106.2', 'false-fallback-builds-but-runtime-fails'],
};

function git(...args) {
  const result = spawnSync('git', args, { cwd: root, encoding: 'utf8', timeout: 30_000 });
  assert.ifError(result.error); assert.equal(result.status, 0, result.stderr);
  return result.stdout.trim();
}

function inputs() {
  const prefix = 'fixtures/precodex-major-contracts/';
  const repository = git('rev-parse', '--show-toplevel');
  const names = git('ls-files', '-z', '--', '.').split('\0').filter(Boolean);
  const values = names.map(name => ({ path: prefix + name,
    sha256: sha256(fs.readFileSync(path.join(root, name))), bytes: fs.statSync(path.join(root, name)).size }));
  assert.ok(values.length > 40, 'Fixture source must be tracked before qualification');
  const dirty = git('status', '--porcelain', '--untracked-files=normal', '--', '.');
  return { repository, sourceCommit: git('rev-parse', 'HEAD'), clean: dirty === '', files: values };
}

async function main() {
  const args = process.argv.slice(2);
  const selected = args[0] && args[0] !== '--all' ? [args[0]] : Object.keys(manifest.cases);
  assert.ok(selected.every(name => Object.hasOwn(manifest.cases, name)), 'Unknown fixture case');
  assert.deepEqual(Object.keys(manifest.cases).sort(), Object.keys(contracts).sort(), 'Complete reviewed case set');
  const reportOption = args.indexOf('--report');
  assert.ok(args.length === 0 || args.length === 1 || args.length === 3 && reportOption === 1,
    'Usage: node check.cjs [case|--all] [--report path]');
  assert.equal(process.versions.node, manifest.node, 'Exact qualified Node version');
  const before = inputs();
  const tools = arm('tools');
  const report = { schema: 1, sourceCommit: before.sourceCommit, sourceClean: before.clean,
    inputSha256: sha256(JSON.stringify(before.files)), inputs: before.files,
    platform: process.platform, arch: process.arch, node: process.version,
    tools: { dependencies: tools.dependencies, lockSha256: tools.lockSha256 },
    workflow: { runId: process.env.GITHUB_RUN_ID || null, attempt: process.env.GITHUB_RUN_ATTEMPT || null },
    cases: [] };
  try {
    for (const name of selected) {
      try {
        const outcome = await require('./' + name + '.cjs')();
        const expected = manifest.cases[name];
        for (const key of ['package', 'from', 'to']) assert.equal(outcome[key], expected[key], 'Case transition identity');
        assert.deepEqual([outcome.package, outcome.from, outcome.to], contracts[name].slice(0, 3));
        assert.ok((outcome.negatives || outcome.scenarios).includes(contracts[name][3]), 'Independent control identity');
        report.cases.push({ id: name, status: 'passed', ...outcome });
      } catch (error) {
        report.cases.push({ id: name, status: 'failed', error: error.stack });
        process.exitCode = 1;
      }
    }
    assert.deepEqual(inputs(), before, 'Tracked fixture input changed during execution');
    if (process.env.GITHUB_ACTIONS === 'true') assert.equal(before.clean, true, 'CI evidence requires a clean source');
  } finally {
    if (reportOption !== -1) {
      const destination = path.resolve(args[reportOption + 1]);
      fs.mkdirSync(path.dirname(destination), { recursive: true });
      fs.writeFileSync(destination, JSON.stringify(report, null, 2) + '\n');
    }
    console.log(JSON.stringify(report, null, 2));
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
