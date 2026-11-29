'use strict';
const assert = require('node:assert/strict');
const { once } = require('node:events');
const v4 = require('./before/node_modules/express');
const v5 = require('./after/node_modules/express');

function mount(express, wildcard) {
  const app = express();
  const api = express.Router();
  api.use(express.json());
  api.post('/orders', (req, res, next) => {
    if (!req.body || req.body.quantity !== 3) return next(Object.assign(new Error('quantity'), { status: 422 }));
    res.status(201).json({ accepted: 3 });
  });
  api.all(wildcard, (_req, res) => res.status(404).json({ error: 'api route' }));
  api.use((error, _req, res, _next) => res.status(error.status || 500).json({
    error: error.type === 'entity.parse.failed' ? 'invalid JSON' : error.message,
  }));
  app.use('/api', api);
  app.use((_req, res) => res.status(404).json({ error: 'host route' }));
  return app;
}
const cases = [
  ['GET', '/api', null, 404, { error: 'api route' }],
  ['GET', '/api/v1/missing', null, 404, { error: 'api route' }],
  ['GET', '/outside', null, 404, { error: 'host route' }],
  ['POST', '/api/orders', '{"quantity":3}', 201, { accepted: 3 }],
  ['POST', '/api/orders', '{}', 422, { error: 'quantity' }],
  ['POST', '/api/orders', '{', 400, { error: 'invalid JSON' }],
];
async function requests(app) {
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  try {
    const observed = [];
    for (const [method, route, body] of cases) {
      const response = await fetch('http://127.0.0.1:' + server.address().port + route, {
        method, body, headers: { 'Content-Type': 'application/json' }, signal: AbortSignal.timeout(5000),
      });
      observed.push([route, response.status, await response.json()]);
    }
    return observed;
  } finally {
    const closed = once(server, 'close');
    server.close();
    server.closeAllConnections();
    await closed;
  }
}
async function main() {
  const expected = cases.map(([,route,,status,body]) => [route, status, body]);
  const baseline = await requests(mount(v4, '*'));
  assert.deepEqual(baseline, expected);
  assert.throws(() => mount(v5, '*'), /Missing parameter name/i);
  const partial = await requests(mount(v5, '/*splat'));
  assert.deepEqual(partial[0], ['/api', 404, { error: 'host route' }]);
  assert.deepEqual(partial.slice(1), expected.slice(1));
  const repaired = await requests(mount(v5, '/{*splat}'));
  assert.deepEqual(repaired, expected);
  console.log(JSON.stringify({ baseline, held: 'Missing parameter name', partial, repaired }));
}
main().catch(error => { console.error(error); process.exitCode = 1; });
