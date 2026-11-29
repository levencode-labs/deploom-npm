'use strict';

const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const {createHash, generateKeyPairSync, verify} = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {test} = require('node:test');

const script = path.join(__dirname, '..', 'cache', 'knowledge-freshness.cjs');
const age = 7 * 86400;
const digest = bytes => createHash('sha256').update(bytes).digest();

test('signs both exact indices and rejects unsafe publication statements', t => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'deploom-freshness-'));
  t.after(() => fs.rmSync(dir, {recursive: true, force: true}));
  const {publicKey, privateKey} = generateKeyPairSync('ed25519');
  const pin = path.join(dir, 'public.hex');
  fs.writeFileSync(pin, Buffer.from(publicKey.export({format: 'jwk'}).x, 'base64url').toString('hex'));
  const env = {...process.env,
    DEPLOOM_RECORDS_SIGNING_KEY: privateKey.export({format: 'der', type: 'pkcs8'}).toString('base64')};
  function run(args, expected) {
    const result = spawnSync(process.execPath, [script, ...args], {env, encoding: 'utf8'});
    assert.ifError(result.error);
    assert.equal(result.status, expected, result.stderr);
  }

  const now = Math.floor(Date.now() / 1000);
  for (const editionSchema of [2, 3]) {
    const index = path.join(dir, 'index-' + editionSchema + '.json');
    const statement = path.join(dir, 'freshness-' + editionSchema + '.json');
    const signature = path.join(dir, 'freshness-' + editionSchema + '.sig');
    const raw = Buffer.from(JSON.stringify({schema: editionSchema, revision: 71}));
    fs.writeFileSync(index, raw);
    run(['prepare', index, statement, String(now)], 0);
    run(['sign', index, statement, signature, pin], 0);
    assert.deepEqual(fs.readFileSync(index), raw);
    const proof = fs.readFileSync(statement);
    assert.deepEqual(JSON.parse(proof), {schema: 1, editionSchema, revision: 71,
      indexSha256: digest(raw).toString('hex'), issuedAt: now, expiresAt: now + age});
    assert.ok(verify(null, Buffer.concat([Buffer.from('DepLoom public migration freshness v1\0'),
      digest(proof)]), publicKey, fs.readFileSync(signature)));

    fs.unlinkSync(signature);
    fs.appendFileSync(index, '\n');
    run(['sign', index, statement, signature, pin], 1);
    fs.writeFileSync(index, raw);
    fs.writeFileSync(statement, JSON.stringify({...JSON.parse(proof), expiresAt: now + age + 1}) + '\n');
    run(['sign', index, statement, signature, pin], 1);
    fs.unlinkSync(statement);
    run(['prepare', index, statement, String(now - age - 30)], 0);
    run(['sign', index, statement, signature, pin], 1);
    assert.ok(!fs.existsSync(signature));
  }
});
