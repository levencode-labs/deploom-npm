'use strict';

const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const HERE = __dirname;
const args = process.argv.slice(2);
const options = {};
for (let i = 0; i < args.length; i += 2) {
  assert.ok(['--output', '--manager'].includes(args[i]) && args[i + 1] && !Object.hasOwn(options, args[i]), 'Use --manager npm|pnpm|yarn and --output report.json');
  options[args[i]] = args[i + 1];
}
const manager = options['--manager'] || 'npm';
const managers = {
  npm: { version: '11.16.0', package: 'npm', cli: 'bin/npm-cli.js', lock: 'package-lock.json', mode: 'node-modules' },
  pnpm: { version: '10.29.3', package: 'pnpm', cli: 'bin/pnpm.cjs', lock: 'pnpm-lock.yaml', mode: 'isolated-node-modules' },
  yarn: { version: '4.12.0', package: '@yarnpkg/cli-dist', cli: 'bin/yarn.js', lock: 'yarn.lock', mode: 'pnp' },
};
assert.ok(Object.hasOwn(managers, manager), 'Unknown manager');
const policy = managers[manager];
const managerCLI = path.join(HERE, 'tools/node_modules', policy.package, policy.cli);
const output = options['--output'] ? path.resolve(options['--output']) : null;
const expected = { currency: 'USD', subtotalCents: 2500, taxCents: 188, totalCents: 2688 };
const compiler5 = require('typescript-before');
const compiler6 = require('typescript-after');
const compilers = {
  '5.9.2': require.resolve('typescript-before/bin/tsc'),
  '6.0.3': require.resolve('typescript-after/bin/tsc'),
};
const hash = value => createHash('sha256').update(value).digest('hex');
const bytes = file => fs.readFileSync(file);
const json = file => JSON.parse(bytes(file));
const writeJSON = (file, value) => fs.writeFileSync(file, JSON.stringify(value, null, 2) + '\n');
const normal = text => text.replaceAll('\\', '/');
const report = {
  schema: 2,
  manager,
  fixture: 'stageb-typescript-workspaces',
  status: 'running',
  toolchain: { node: process.version, platform: process.platform, arch: process.arch },
  transition: { package: 'typescript', from: '5.9.2', to: '6.0.3' },
  cases: [],
  fixtureSha256: hash(bytes(__filename)),
  toolchainLockSha256: hash(bytes(path.join(HERE, 'package-lock.json'))),
  workspaceLockSha256: hash(bytes(path.join(HERE, 'workspace', policy.lock))),
  managerToolsLockSha256: hash(bytes(path.join(HERE, 'tools/package-lock.json'))),
  workspaceLockPath: 'workspace/' + policy.lock,
};
let temporary;

function run(executable, argv, cwd) {
  const result = spawnSync(executable, argv, {
    cwd, encoding: 'utf8', timeout: 90000, maxBuffer: 4 * 1024 * 1024,
    windowsHide: true,
    env: { ...process.env, NODE_PATH: '', NODE_OPTIONS: '', NO_COLOR: '1', FORCE_COLOR: '0', CI: '1', YARN_ENABLE_NETWORK: '0' },
  });
  if (result.error) throw result.error;
  assert.equal(result.signal, null, `Process interrupted: ${result.signal}`);
  return { exit: result.status, stdout: result.stdout, stderr: result.stderr };
}

function summary(result, root) {
  const clean = text => normal(text).replaceAll(normal(root), '<workspace>').trim();
  return {
    exit: result.exit,
    diagnostics: [...new Set([...result.stdout.matchAll(/error TS(\d+):/g)].map(match => Number(match[1])))].sort((a, b) => a - b),
    stdout: clean(result.stdout), stderr: clean(result.stderr),
  };
}

function configuration(root, mode) {
  if (mode === 'baseline') return;
  const file = path.join(root, 'tsconfig.base.json');
  const config = json(file);
  delete config.compilerOptions.baseUrl;
  if (mode === 'patched') {
    for (const name of Object.keys(config.compilerOptions.paths)) {
      config.compilerOptions.paths[name] = config.compilerOptions.paths[name].map(value => './' + value);
    }
  }
  writeJSON(file, config);
}

function installCase(name, mode) {
  const root = path.join(temporary, name);
  fs.cpSync(path.join(HERE, 'workspace'), root, { recursive: true });
  configuration(root, mode);
  const manifestPath = path.join(root, 'package.json');
  const manifest = json(manifestPath);
  manifest.packageManager = `${manager}@${policy.version}`;
  writeJSON(manifestPath, manifest);
  const lock = path.join(root, policy.lock);
  const before = hash(bytes(lock));
  if (manager === 'yarn') fs.mkdirSync(path.join(root, '.yarn/cache'), { recursive: true });
  const command = manager === 'npm'
    ? ['ci', '--offline', '--ignore-scripts', '--no-audit', '--no-fund', '--engine-strict', '--strict-peer-deps']
    : manager === 'pnpm'
      ? ['install', '--offline', '--frozen-lockfile', '--ignore-scripts', '--strict-peer-dependencies', '--store-dir', path.join(temporary, 'pnpm-store')]
      : ['install', '--immutable', '--immutable-cache', '--mode=skip-build'];
  const result = run(process.execPath, [managerCLI, ...command], root);
  assert.equal(result.exit, 0, result.stdout + result.stderr);
  assert.equal(hash(bytes(lock)), before, 'Offline workspace install changed the lock');
  const links = [['app', 'contracts'], ['app', 'domain'], ['domain', 'contracts']];
  for (const [consumer, dependency] of links) {
    let linked;
    if (manager === 'yarn') {
      const script = "const p=require('pnpapi'); console.log(p.resolveToUnqualified(process.argv[1], process.argv[2]));";
      const probe = run(process.execPath, ['--require', path.join(root, '.pnp.cjs'), '-e', script,
        '@deploom-stageb/' + dependency, path.join(root, 'packages', consumer, 'src/index.ts')], root);
      assert.equal(probe.exit, 0, probe.stdout + probe.stderr);
      linked = fs.realpathSync.native(probe.stdout.trim());
      assert.equal(fs.existsSync(path.join(root, 'node_modules')), false, 'Yarn PnP silently used node_modules');
    } else {
      const base = manager === 'npm' ? root : path.join(root, 'packages', consumer);
      linked = fs.realpathSync.native(path.join(base, 'node_modules/@deploom-stageb', dependency));
    }
    assert.equal(linked, fs.realpathSync.native(path.join(root, 'packages', dependency)), 'Manager did not resolve the exact local workspace');
  }
  for (const name of ['contracts', 'domain', 'app']) {
    assert.equal(fs.existsSync(path.join(root, 'packages', name, 'dist')), false, 'A case inherited stale outputs');
  }
  return { root, install: { exit: 0, manager, managerVersion: policy.version, mode: policy.mode,
    offline: true, lockfileUnchanged: true, localWorkspaceLinks: links.length } };
}

function build(root, compiler, extra = []) {
  return summary(run(process.execPath, [compilers[compiler], '--build', '--pretty', 'false', ...extra], root), root);
}

function app(root) {
  const result = run(process.execPath, [...(manager === 'yarn' ? ['--require', path.join(root, '.pnp.cjs')] : []), path.join(root, 'packages/app/dist/index.js')], root);
  assert.equal(result.exit, 0, result.stdout + result.stderr);
  return { exit: result.exit, value: JSON.parse(result.stdout.trim()) };
}

function reject(result, codes) {
  assert.notEqual(result.exit, 0, 'Broken configuration unexpectedly built');
  assert.deepEqual(result.diagnostics, codes, result.stdout);
}

function declarationBoundary(root, compiler) {
  const result = run(process.execPath, [compilers[compiler], '--project', 'packages/app', '--listFilesOnly', '--pretty', 'false'], root);
  assert.equal(result.exit, 0, result.stdout + result.stderr);
  const identity = file => normal(fs.realpathSync.native(file));
  const files = result.stdout.split(/\r?\n/).filter(Boolean).map(identity);
  for (const name of ['contracts', 'domain']) {
    assert.ok(files.includes(identity(path.join(root, 'packages', name, 'dist/index.d.ts'))), 'Consumer did not use the emitted declaration');
    assert.ok(!files.includes(identity(path.join(root, 'packages', name, 'src/index.ts'))), 'Consumer crossed the declaration boundary through source');
  }
  const domainDeclaration = fs.readFileSync(path.join(root, 'packages/domain/dist/index.d.ts'), 'utf8');
  assert.match(domainDeclaration, /priceInvoice\(invoice: Invoice\): Receipt;/);
  return { emittedDeclarationsConsumed: ['contracts', 'domain'], dependencySourceFilesConsumed: [] };
}

try {
  assert.equal(process.version, 'v24.18.0', 'Use the exact fixture Node.js toolchain');
  assert.equal(compiler5.version, '5.9.2');
  assert.equal(compiler6.version, '6.0.3');
  assert.equal(json(path.join(HERE, 'tools/node_modules', policy.package, 'package.json')).version, policy.version);
  const managerProbe = run(process.execPath, [managerCLI, '--version'], os.tmpdir());
  assert.equal(managerProbe.exit, 0, managerProbe.stderr);
  assert.equal(managerProbe.stdout.trim(), policy.version, 'Use the exact fixture package manager');
  report.toolchain.manager = manager;
  report.toolchain.managerVersion = policy.version;
  report.toolchain.mode = policy.mode;
  if (manager === 'npm') report.toolchain.npm = policy.version;
  report.toolchain.typescriptBefore = compiler5.version;
  report.toolchain.typescriptAfter = compiler6.version;
  temporary = fs.mkdtempSync(path.join(os.tmpdir(), 'deploom-tsb-'));

  const baseline = installCase('baseline', 'baseline');
  const baselineBuild = build(baseline.root, '5.9.2');
  assert.equal(baselineBuild.exit, 0, baselineBuild.stdout);
  const baselineApp = app(baseline.root);
  assert.deepEqual(baselineApp.value, expected);
  const baselineBoundary = declarationBoundary(baseline.root, '5.9.2');
  report.cases.push({ id: 'baseline', expected: 'pass', compiler: '5.9.2', install: baseline.install, build: baselineBuild, runtime: baselineApp, ...baselineBoundary });

  const held = installCase('held', 'baseline');
  const heldBuild = build(held.root, '6.0.3');
  reject(heldBuild, [5101, 6305, 7006]);
  assert.equal(fs.existsSync(path.join(held.root, 'packages/app/dist/index.js')), false);
  report.cases.push({ id: 'target-unchanged', expected: 'reject', compiler: '6.0.3', install: held.install, build: heldBuild, runtime: { status: 'blocked' } });

  const partial = installCase('partial', 'removed-only');
  const partialBuild = build(partial.root, '6.0.3');
  reject(partialBuild, [5090, 6305, 7006]);
  report.cases.push({ id: 'remove-baseurl-only', expected: 'reject', compiler: '6.0.3', install: partial.install, build: partialBuild, runtime: { status: 'blocked' } });

  const patched = installCase('patched', 'patched');
  const patchedBuild = build(patched.root, '6.0.3');
  assert.equal(patchedBuild.exit, 0, patchedBuild.stdout);
  const patchedApp = app(patched.root);
  assert.deepEqual(patchedApp.value, expected);
  const patchedBoundary = declarationBoundary(patched.root, '6.0.3');
  report.cases.push({ id: 'target-patched', expected: 'pass', compiler: '6.0.3', install: patched.install, build: patchedBuild, runtime: patchedApp, ...patchedBoundary });

  const missingReference = installCase('no-reference', 'patched');
  const appConfigPath = path.join(missingReference.root, 'packages/app/tsconfig.json');
  const appConfig = json(appConfigPath);
  delete appConfig.references;
  writeJSON(appConfigPath, appConfig);
  const noReferenceBuild = build(missingReference.root, '6.0.3');
  reject(noReferenceBuild, [6059, 6307]);
  report.cases.push({ id: 'missing-project-references', expected: 'reject', compiler: '6.0.3', install: missingReference.install, build: noReferenceBuild, runtime: { status: 'blocked' } });

  const declarationPath = path.join(patched.root, 'packages/domain/dist/index.d.ts');
  const declaration = fs.readFileSync(declarationPath, 'utf8');
  assert.ok(declaration.includes('): Receipt;'));
  fs.writeFileSync(declarationPath, declaration.replace('): Receipt;', '): Promise<Receipt>;'));
  const wrongDeclaration = summary(run(process.execPath, [compilers['6.0.3'], '--project', 'packages/app', '--noEmit', '--pretty', 'false'], patched.root), patched.root);
  reject(wrongDeclaration, [2739]);
  fs.writeFileSync(declarationPath, declaration);
  report.cases.push({ id: 'declaration-contract-mismatch', expected: 'reject', compiler: '6.0.3', build: wrongDeclaration, runtime: { status: 'blocked' } });

  const contractsPath = path.join(patched.root, 'packages/contracts/src/index.ts');
  const contracts = fs.readFileSync(contractsPath, 'utf8');
  fs.writeFileSync(contractsPath, contracts.replace('taxBasisPoints = 750', 'taxBasisPoints = 1000'));
  const incrementalBuild = build(patched.root, '6.0.3');
  assert.equal(incrementalBuild.exit, 0, incrementalBuild.stdout);
  const incrementalApp = app(patched.root);
  assert.deepEqual(incrementalApp.value, { ...expected, taxCents: 250, totalCents: 2750 });
  assert.match(fs.readFileSync(path.join(patched.root, 'packages/contracts/dist/index.d.ts'), 'utf8'), /taxBasisPoints = 1000/);
  report.cases.push({ id: 'incremental-reference-rebuild', expected: 'pass', compiler: '6.0.3', build: incrementalBuild, runtime: incrementalApp });

  const emittedApp = path.join(patched.root, 'packages/app/dist/index.js');
  const staleHash = hash(bytes(emittedApp));
  const appSource = path.join(patched.root, 'packages/app/src/index.ts');
  fs.writeFileSync(appSource, fs.readFileSync(appSource, 'utf8').replace("currency: 'USD'", "currency: 'EUR'"));
  const failedRebuild = build(patched.root, '6.0.3');
  reject(failedRebuild, [2322]);
  assert.equal(hash(bytes(emittedApp)), staleHash, 'noEmitOnError should retain the old JS without accepting it');
  // Deliberately execute the stale output as a negative control, never as acceptance.
  const staleRuntime = app(patched.root);
  assert.deepEqual(staleRuntime.value, incrementalApp.value);
  const stale = { accepted: failedRebuild.exit === 0 && staleRuntime.exit === 0 };
  assert.equal(stale.accepted, false);
  report.cases.push({ id: 'stale-js-cannot-prove-build', expected: 'reject', compiler: '6.0.3', build: failedRebuild, staleRuntime, emittedJsUnchanged: true, accepted: stale.accepted });

  report.status = 'passed';
  report.completedAt = new Date().toISOString();
  console.log(`PASS: TypeScript 5.9.2 -> 6.0.3, three ${manager} workspaces, eight behavioral/build controls.`);
} catch (error) {
  report.status = 'failed';
  report.error = { name: error.name, message: error.message };
  throw error;
} finally {
  if (output) {
    fs.mkdirSync(path.dirname(output), { recursive: true });
    writeJSON(output, report);
  }
  if (temporary) fs.rmSync(temporary, { recursive: true, force: true });
}
