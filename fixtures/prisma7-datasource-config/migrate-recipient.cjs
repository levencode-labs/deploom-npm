'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { DatabaseSync } = require('node:sqlite');

const project = fs.mkdtempSync(path.join(__dirname, 'after', 'migration-recipient-'));
const database = path.join(project, 'recipient.db');
const migrations = path.join(project, 'migrations');
fs.mkdirSync(migrations);
fs.writeFileSync(path.join(migrations, 'migration_lock.toml'), 'provider = "sqlite"\n');

function migration(name, sql) {
  const folder = path.join(migrations, name);
  fs.mkdirSync(folder);
  fs.writeFileSync(path.join(folder, 'migration.sql'), sql, { flag: 'wx' });
}
function schema(legacy, addStatus = false) {
  const lines = ['datasource db {', '  provider = "sqlite"'];
  if (legacy) lines.push('  url = "file:./recipient.db"');
  lines.push('}', 'model Review {', '  id Int @id', '  body String');
  if (addStatus) lines.push('  status String @default("open")');
  lines.push('}');
  fs.writeFileSync(path.join(project, 'schema.prisma'), lines.join('\n') + '\n');
}
function deploy(stage, version, expectSuccess) {
  const modules = path.join(__dirname, stage, 'node_modules', 'prisma');
  assert.equal(require(path.join(modules, 'package.json')).version, version);
  const result = spawnSync(process.execPath, [path.join(modules, 'build/index.js'), 'migrate', 'deploy', '--schema', 'schema.prisma'], {
    cwd: project, encoding: 'utf8', timeout: 90000, env: { ...process.env, CHECKPOINT_DISABLE: '1', NO_COLOR: '1' },
  });
  if (result.error) throw result.error;
  const output = result.stdout + result.stderr;
  if (expectSuccess) assert.equal(result.status, 0, output);
  else {
    assert.notEqual(result.status, 0);
    assert.match(output, /datasource property.*url.*no longer supported/i);
  }
}
function readback() {
  const db = new DatabaseSync(database, { readOnly: true });
  try {
    return {
      rows: db.prepare('select * from Review order by id').all().map(row => ({ ...row })),
      applied: db.prepare('select migration_name from _prisma_migrations where finished_at is not null order by migration_name').all().map(row => row.migration_name),
      attempts: db.prepare('select count(*) as n from _prisma_migrations').get().n,
    };
  } finally { db.close(); }
}

schema(true);
migration('20261001000000_baseline', 'CREATE TABLE "Review" ("id" INTEGER PRIMARY KEY, "body" TEXT NOT NULL);');
deploy('before', '6.19.3', true);
const db = new DatabaseSync(database);
try { db.prepare('insert into Review(id,body) values(?,?)').run(7, 'preserved'); } finally { db.close(); }
const before = readback();
assert.deepEqual(before, {rows: [{id: 7, body: 'preserved'}], applied: ['20261001000000_baseline'], attempts: 1});
migration('20261002000000_status', 'ALTER TABLE "Review" ADD COLUMN "status" TEXT NOT NULL DEFAULT \'open\';');
fs.writeFileSync(path.join(project, 'prisma.config.ts'),
  'import {defineConfig} from "prisma/config";\nexport default defineConfig({schema:"schema.prisma", migrations:{path:"migrations"}, datasource:{url:"file:./recipient.db"}});\n');
schema(true, true);
deploy('after', '7.10.0', false);
assert.deepEqual(readback(), before);
schema(false, true);
deploy('after', '7.10.0', true);
const after = readback();
assert.deepEqual(after, {rows: [{id: 7, body: 'preserved', status: 'open'}], applied: [...before.applied, '20261002000000_status'], attempts: 2});
deploy('after', '7.10.0', true);
assert.deepEqual(readback(), after);
console.log(JSON.stringify({ before, held: before, after, repeated: after }));
