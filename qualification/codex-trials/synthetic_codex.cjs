#!/usr/local/bin/node
'use strict';
// Test-only executable. Production registration rejects this image's label.
const fs = require('node:fs');
const crypto = require('node:crypto');
const child = require('node:child_process');
const args = process.argv.slice(2);
if (args.length === 1 && args[0] === '--version') {
  console.log('codex-cli 0.165.0');
  process.exit(0);
}
if (args[0] !== '--synthetic-action') throw new Error('Synthetic commands only; this is not Codex.');
const action = args[1];
const task = args[args.indexOf('--task') + 1];
const emit = row => process.stdout.write(JSON.stringify(row) + '\n');
emit({ type: 'thread.started', thread_id: 'synthetic-' + crypto.randomUUID() });
emit({ type: 'turn.started' });
if (action === 'hang') {
  child.spawn(process.execPath, ['-e', 'setInterval(() => {}, 1000)'], { detached: true, stdio: 'ignore' }).unref();
  setInterval(() => {}, 1000);
} else if (action === 'repair' || action === 'held') {
  const lock = JSON.parse(fs.readFileSync('approved-target-lock.json', 'utf8'));
  const manifest = JSON.parse(fs.readFileSync('package.json', 'utf8'));
  manifest.dependencies = lock.packages[''].dependencies;
  fs.writeFileSync('package.json', JSON.stringify(manifest, null, 2) + '\n');
  fs.writeFileSync('package-lock.json', JSON.stringify(lock, null, 2) + '\n');
  if (action === 'repair') {
    if (task !== 'chalk') throw new Error('This infrastructure control registers only Chalk.');
    fs.writeFileSync('consumer.cjs', fs.readFileSync('consumer.cjs', 'utf8').replace("require('chalk')", "(await import('chalk')).default"));
  }
  emit({ type: 'item.completed', item: { id: 'synthetic-repair', type: 'file_change' } });
  emit({ type: 'turn.completed', usage: { input_tokens: 10, cached_input_tokens: 0, output_tokens: 5 } });
} else {
  throw new Error('Unknown synthetic action.');
}
