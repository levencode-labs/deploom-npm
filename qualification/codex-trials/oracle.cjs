'use strict';
// Evaluator-owned observation runner. Expected values live in the parent Python
// evaluator, never in this child or the editable project. A child exit code alone
// is not evidence that the registered observations were made.
const path = require('node:path');
const { readFileSync } = require('node:fs');
const { once } = require('node:events');
const stringify = JSON.stringify;
const write = process.stdout.write.bind(process.stdout);
const fetchResponse = globalThis.fetch;
const [task, project, runId] = process.argv.slice(2);
const inputs = JSON.parse(readFileSync(0, 'utf8'));
const marker = 'DEPLOOM_OBSERVATIONS_V1 ';

async function main() {
  if (!['chalk', 'commander', 'express', 'prettier', 'zod', 'typescript'].includes(task)) {
    throw new Error('Unregistered observation task');
  }
  const consumer = require(path.resolve(project, task === 'typescript' ? 'dist/main.js' : 'consumer.cjs'));
  const observations = [];
  let server;
  try {
    if (task === 'express') {
      server = consumer().listen(0, '127.0.0.1');
      await once(server, 'listening');
    }
    for (const input of inputs) {
      try {
        let value;
        if (task === 'express') {
          const response = await fetchResponse('http://127.0.0.1:' + server.address().port + input.path,
            { method: input.method });
          value = { status: response.status, body: await response.text() };
        } else {
          const call = task === 'typescript' ? consumer.format : consumer;
          value = await call(...input.args);
        }
        observations.push({ kind: 'return', value });
      } catch (error) {
        observations.push({ kind: 'throw', name: String(error?.name), message: String(error?.message) });
      }
    }
  } finally {
    if (server) await new Promise(resolve => server.close(resolve));
  }
  write(marker + stringify({ schema: 1, task, runId, observations }) + '\n');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
