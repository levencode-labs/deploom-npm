'use strict';

const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const { readFileSync, writeFileSync } = require('node:fs');
const { createRequire } = require('node:module');
const path = require('node:path');

const versions = { before: '10.4.20', after: '11.0.0' };
const dependencies = ['@nestjs/core', '@nestjs/common'];
const digest = (bytes, method = 'sha256', encoding = 'hex') =>
  createHash(method).update(bytes).digest(encoding);
const readJson = filename => JSON.parse(readFileSync(filename));

function verifyArchives(root, version) {
  const lockBytes = readFileSync(path.join(root, 'package-lock.json'));
  const lock = JSON.parse(lockBytes);
  assert.equal(lock.lockfileVersion, 3);
  const installed = createRequire(path.join(root, 'package.json'));
  const archives = dependencies.map((name, index) => {
    const slot = 'node_modules/' + name;
    const location = path.join(root, slot);
    const manifest = readJson(path.join(location, 'package.json'));
    const record = lock.packages[slot];
    const pkg = name.split('/').pop();
    const url = 'https://registry.npmjs.org/' + name + '/-/' + pkg + '-' + version + '.tgz';
    assert.equal(manifest.name, name);
    assert.equal(manifest.version, version);
    assert.equal(record.version, version);
    assert.equal(record.resolved, url);

    const packed = readJson(path.join(root, 'pack-' + index + '.json'));
    assert.equal(packed.length, 1);
    const entry = packed[0];
    const archiveDir = path.join(root, 'archives');
    const archive = path.join(archiveDir, entry.filename);
    assert.equal(path.dirname(archive), archiveDir);
    assert.equal(entry.name, name);
    assert.equal(entry.version, version);
    const bytes = readFileSync(archive);
    const integrity = 'sha512-' + digest(bytes, 'sha512', 'base64');
    assert.equal(integrity, record.integrity);
    assert.equal(integrity, entry.integrity);

    const relativeEntry = path.relative(location, installed.resolve(name)).split(path.sep).join('/');
    assert(relativeEntry && !relativeEntry.startsWith('..') && !path.isAbsolute(relativeEntry));
    const files = ['package.json', relativeEntry];
    if (name === '@nestjs/core') files.push('injector/compiler.js', 'injector/container.js');
    const verifiedEntries = {};
    for (const file of files) {
      const result = spawnSync('tar', ['-xOf', archive, 'package/' + file]);
      assert.equal(result.status, 0, result.stderr?.toString());
      assert.deepEqual(result.stdout, readFileSync(path.join(location, file)), file);
      verifiedEntries[file] = digest(result.stdout);
    }
    return { package: name, version, url, integrity, archiveSha256: digest(bytes),
      bytes: bytes.length, lockSlot: slot, verifiedEntries };
  });
  const held = Object.fromEntries(['reflect-metadata', 'rxjs'].map(name => {
    const record = lock.packages['node_modules/' + name];
    return [name, { version: record.version, integrity: record.integrity }];
  }));
  return { lockSha256: digest(lockBytes), archives, held };
}

async function probe(root, mode) {
  assert(['separate', 'shared', 'distinct'].includes(mode));
  const installed = createRequire(path.join(root, 'package.json'));
  installed('reflect-metadata');
  const { Module } = installed('@nestjs/common');
  const { NestFactory } = installed('@nestjs/core');

  const optionsToken = 'R17_CONNECTION_OPTIONS';
  const connectionToken = 'R17_CONNECTION';
  const opened = [];
  const closed = [];

  function openConnection(options) {
    const id = opened.push(options.tenant);
    let disposed = false;
    return {
      id,
      request(input) {
        if (disposed) throw new Error('Synthetic connection closed');
        return options.tenant + ':' + input;
      },
      onModuleDestroy() {
        assert.equal(disposed, false, 'a provider must close once');
        disposed = true;
        closed.push(id);
      },
    };
  }

  class ConnectionModule {
    static forRoot(options) {
      return {
        module: ConnectionModule,
        providers: [
          { provide: optionsToken, useValue: options },
          { provide: connectionToken, inject: [optionsToken], useFactory: openConnection },
        ],
        exports: [connectionToken],
      };
    }
  }
  Module({})(ConnectionModule);

  const left = ConnectionModule.forRoot({ tenant: 'primary' });
  const right = mode === 'shared' ? left :
    ConnectionModule.forRoot({ tenant: mode === 'distinct' ? 'secondary' : 'primary' });
  assert.equal(left === right, mode === 'shared');

  class Invoices {}
  class Reports {}
  function declareFeature(type, importedConnection, token) {
    Module({
      imports: [importedConnection],
      providers: [{
        provide: token,
        inject: [connectionToken],
        useFactory: connection => ({ connection, request: input => connection.request(input) }),
      }],
      exports: [token],
    })(type);
  }
  declareFeature(Invoices, left, 'R17_INVOICES');
  declareFeature(Reports, right, 'R17_REPORTS');

  class AppModule {}
  Module({ imports: [Invoices, Reports] })(AppModule);
  const app = await NestFactory.createApplicationContext(AppModule, { logger: false, abortOnError: false });
  let invoices, reports, replies;
  try {
    invoices = app.get('R17_INVOICES');
    reports = app.get('R17_REPORTS');
    replies = [invoices.request('invoice'), reports.request('report')];
    assert.equal(closed.length, 0);
  } finally {
    await app.close();
  }
  assert.throws(() => invoices.request('closed'), { message: 'Synthetic connection closed' });
  assert.throws(() => reports.request('closed'), { message: 'Synthetic connection closed' });
  assert.deepEqual([...closed].sort(), [...new Set([invoices.connection.id, reports.connection.id])].sort());
  return { constructors: opened.length, sameProvider: invoices.connection === reports.connection, replies,
    closedProviders: closed.length, rejectRequestsAfterClose: true };
}

async function main() {
  if (process.argv[2] === '--probe') {
    console.log(JSON.stringify(await probe(process.argv[3], process.argv[4])));
    return;
  }
  const stage = path.resolve(process.argv[2]);
  assert.equal(process.version, 'v24.18.0');
  assert.equal(readFileSync(path.join(stage, 'npm-version.txt'), 'utf8').trim(), '11.16.0');
  const roles = Object.fromEntries(Object.entries(versions).map(([role, version]) =>
    [role, verifyArchives(path.join(stage, role), version)]));
  assert.deepEqual(roles.before.held, roles.after.held);

  function execute(role, mode) {
    const result = spawnSync(process.execPath, [__filename, '--probe', path.join(stage, role), mode],
      { encoding: 'utf8', timeout: 30000 });
    writeFileSync(path.join(stage, role + '-' + mode + '.stdout.txt'), result.stdout || '');
    writeFileSync(path.join(stage, role + '-' + mode + '.stderr.txt'), result.stderr || '');
    if (result.error) throw result.error;
    assert.equal(result.status, 0, result.stderr);
    return JSON.parse(result.stdout);
  }

  const results = {
    before: execute('before', 'separate'),
    heldV11: execute('after', 'separate'),
    sharedV11: execute('after', 'shared'),
    distinctBefore: execute('before', 'distinct'),
    distinctV11: execute('after', 'distinct'),
  };
  const single = { constructors: 1, sameProvider: true, replies: ['primary:invoice', 'primary:report'],
    closedProviders: 1, rejectRequestsAfterClose: true };
  const duplicate = { ...single, constructors: 2, sameProvider: false, closedProviders: 2 };
  const distinct = { ...duplicate, replies: ['primary:invoice', 'secondary:report'] };
  const expected = { before: single, heldV11: duplicate, sharedV11: single,
    distinctBefore: distinct, distinctV11: distinct };
  writeFileSync(path.join(stage, 'evidence.json'), JSON.stringify({
    scope: 'SYNTHETIC_NEST_APPLICATION_CONTEXT',
    migrationGuide: 'https://docs.nestjs.com/v11/migration-guide#module-resolution-algorithm',
    request: 'https://github.com/nrwl/nx/discussions/35511',
    separateFeatureRequest: 'https://github.com/nestjs/nest/issues/14773',
    featureRequestStatus: 'NO_EXACT_TRANSITION',
    lockProvenance: readFileSync(path.join(stage, 'lock-provenance.txt'), 'utf8').trim(),
    platform: process.platform, node: process.version, npm: '11.16.0',
    oracleSha256: digest(readFileSync(__filename)), roles, results,
  }, null, 2) + '\n');
  assert.deepEqual(results, expected);
  console.log(JSON.stringify(results));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
