'use strict';

const {createHash, createPrivateKey, createPublicKey, sign, verify} = require('node:crypto');
const fs = require('node:fs');

const domain = Buffer.from('DepLoom public migration freshness v1\0');
const age = 7 * 86400;
const maxEpoch = 4_102_444_800;
const limit = 1024;

function hash(data) {
  return createHash('sha256').update(data).digest();
}

function prepared(indexRaw, issuedAt) {
  if (!indexRaw.length || indexRaw.length > 2_000_000 || !Number.isSafeInteger(issuedAt)
      || issuedAt <= 0 || issuedAt + age >= maxEpoch) {
    throw Error('Invalid freshness issue time or index size');
  }
  const index = JSON.parse(indexRaw.toString('utf8'));
  if (![2, 3, 4].includes(index.schema) || !Number.isSafeInteger(index.revision) || index.revision < 25) {
    throw Error('Invalid knowledge edition for freshness statement');
  }
  return Buffer.from(JSON.stringify({
    schema: 1,
    editionSchema: index.schema,
    revision: index.revision,
    indexSha256: hash(indexRaw).toString('hex'),
    issuedAt,
    expiresAt: issuedAt + age,
  }) + '\n');
}

function signPrepared(indexFile, statementFile, signatureFile, publicPin) {
  const statement = fs.readFileSync(statementFile);
  if (!statement.length || statement.length > limit) throw Error('Invalid freshness statement size');
  const {issuedAt, expiresAt} = JSON.parse(statement.toString('utf8'));
  if (!statement.equals(prepared(fs.readFileSync(indexFile), issuedAt))) {
    throw Error('Freshness statement does not match the exact prepared index or lifetime');
  }
  const now = Math.floor(Date.now() / 1000);
  if (now < issuedAt || now >= expiresAt) throw Error('Prepared freshness window is not current');
  const secret = process.env.DEPLOOM_RECORDS_SIGNING_KEY;
  delete process.env.DEPLOOM_RECORDS_SIGNING_KEY;
  if (!secret) throw Error('Missing protected signing key');
  const key = createPrivateKey({format: 'der', type: 'pkcs8', key: Buffer.from(secret, 'base64')});
  const publicKey = createPublicKey(key);
  const actual = Buffer.from(publicKey.export({format: 'jwk'}).x, 'base64url').toString('hex');
  if (key.asymmetricKeyType !== 'ed25519' || actual !== fs.readFileSync(publicPin, 'ascii').trim()) {
    throw Error('Signing key does not match pinned consumer key');
  }
  const message = Buffer.concat([domain, hash(statement)]);
  const signature = sign(null, message, key);
  if (signature.length !== 64 || !verify(null, message, publicKey, signature)) {
    throw Error('Freshness signature verification failed');
  }
  fs.writeFileSync(signatureFile, signature, {flag: 'wx'});
}

const [command, ...args] = process.argv.slice(2);
if (command === 'prepare' && args.length === 3) {
  const [indexFile, statementFile, issue] = args;
  if (!/^[0-9]+$/.test(issue)) throw Error('Expected UTC epoch seconds');
  fs.writeFileSync(statementFile, prepared(fs.readFileSync(indexFile), Number(issue)), {flag: 'wx'});
} else if (command === 'sign' && args.length === 4) {
  signPrepared(...args);
} else {
  throw Error('Expected prepare index statement epoch or sign index statement signature pinned-public-hex');
}
