'use strict';
const assert = require('node:assert/strict');
const { once } = require('node:events');
const express = require('../express5-root-wildcard/after/node_modules/express');
const zod3 = require('zod-before');
const zod4 = require('zod-after');
const compat = require('zod-after/v3');

async function exercise(zod, field) {
  const app = express();
  app.use(express.json());
  const schema = zod.object({ email: zod.string().email('invalid address') });
  app.post('/subscribe', (req, res) => {
    const parsed = schema.safeParse(req.body);
    if (parsed.success) return res.status(201).json({ accepted: true });
    const issue = parsed.error[field][0];
    res.status(422).json({ message: issue.message, path: issue.path });
  });
  app.post('/other', (_req, res) => {
    const unrelated = { errors: [{ code: 'legacy-domain-error' }] };
    res.status(409).json(unrelated.errors[0]);
  });
  app.use((error, _req, res, _next) => {
    if (error.type === 'entity.parse.failed') return res.status(400).json({ message: 'malformed JSON' });
    res.status(500).json({ name: error.name });
  });
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  try {
    const cases = [
      ['/subscribe', '{"email":"name@example.com"}'],
      ['/subscribe', '{"email":"bad"}'],
      ['/subscribe', '{'],
      ['/other', '{}'],
    ];
    const result = [];
    for (const [route, body] of cases) {
      const response = await fetch('http://127.0.0.1:' + server.address().port + route, {
        method: 'POST', headers: {'content-type': 'application/json'}, body, signal: AbortSignal.timeout(5000),
      });
      result.push([response.status, await response.json()]);
    }
    return result;
  } finally {
    const closed = once(server, 'close');
    server.close(); server.closeAllConnections();
    await closed;
  }
}
async function main() {
  const expected = [[201, {accepted: true}], [422, {message: 'invalid address', path: ['email']}],
    [400, {message: 'malformed JSON'}], [409, {code: 'legacy-domain-error'}]];
  const baseline = await exercise(zod3, 'errors');
  assert.deepEqual(baseline, expected);
  const held = await exercise(zod4, 'errors');
  const changed = expected.map((item, index) => index === 1 ? [500, {name: 'TypeError'}] : item);
  assert.deepEqual(held, changed);
  const repair = await exercise(zod4, 'issues');
  assert.deepEqual(repair, expected);
  const compatibilityEntrypoint = await exercise(compat, 'errors');
  assert.deepEqual(compatibilityEntrypoint, expected);
  console.log(JSON.stringify({baseline, held, repair, compatibilityEntrypoint}));
}
main().catch(error => { console.error(error); process.exitCode = 1; });
