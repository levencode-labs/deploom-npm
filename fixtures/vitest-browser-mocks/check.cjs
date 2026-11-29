'use strict';
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { stripVTControlCharacters } = require('node:util');

const digest = data => createHash('sha256').update(data).digest('hex');

async function main() {
  const report = {};
  const fixture = __dirname;
  const test = fs.readFileSync(path.join(fixture, 'form.spec.js'), 'utf8');
  for (const version of ['v4', 'v5']) {
    const cwd = path.join(fixture, version);
    const lockBytes = fs.readFileSync(path.join(cwd, 'package-lock.json'));
    const lock = JSON.parse(lockBytes);
    report[version] = { lockSha256: digest(lockBytes), archives: {}, phases: [] };
    for (const name of ['vite', 'vitest', '@vitest/browser-playwright', 'playwright']) {
      const row = lock.packages['node_modules/' + name];
      const url = new URL(row.resolved);
      assert.equal(url.origin, 'https://registry.npmjs.org');
      const http = await fetch(url, { redirect: 'error', signal: AbortSignal.timeout(45000) });
      assert.equal(http.status, 200);
      let bytes = 0;
      const sha256 = createHash('sha256');
      const sha512 = createHash('sha512');
      for await (const chunk of http.body) {
        bytes += chunk.length;
        assert(bytes <= 16 * 1024 * 1024);
        sha256.update(chunk);
        sha512.update(chunk);
      }
      assert(bytes > 0);
      assert.equal('sha512-' + sha512.digest('base64'), row.integrity);
      report[version].archives[name] = { version: row.version, sha256: sha256.digest('hex'), bytes, integrity: row.integrity };
    }
    const { chromium } = require(path.join(cwd, 'node_modules/playwright'));
    const browser = await chromium.launch({headless: true, timeout: 30000});
    try { report[version].chromium = browser.version(); } finally { await browser.close(); }
    for (const name of ['value.js', 'label.js', 'vitest.config.mjs']) {
      fs.copyFileSync(path.join(fixture, name), path.join(cwd, name), fs.constants.COPYFILE_EXCL);
    }
    const spec = path.join(cwd, 'form.spec.js');
    for (const phase of version === 'v4' ? ['baseline'] : ['held', 'repaired']) {
      const marker = "vi.mock('./value.js');";
      assert.equal(test.split(marker).length, 2);
      const source = phase === 'repaired' ? test.replace(marker, "vi.mock('./value.js', { spy: true });") : test;
      fs.writeFileSync(spec, source);
      const result = spawnSync(process.execPath,
        [path.join(cwd, 'node_modules/vitest/vitest.mjs'), 'run', '--cache=false', 'form.spec.js'],
        { cwd, encoding: 'utf8', timeout: 120000, env: { ...process.env, CI: 'true' } });
      if (result.error) throw result.error;
      const output = stripVTControlCharacters(result.stdout + result.stderr);
      console.error(output);
      if (phase === 'held') {
        assert.equal(result.status, 1);
        assert.match(output, /from-vite-plugin/);
        assert.match(output, /no mock value/);
      } else {
        assert.equal(result.status, 0);
        assert.match(output, /Tests\s+1 passed/);
      }
      report[version].phases.push({ phase, exitCode: result.status, specSha256: digest(source), outputSha256: digest(output) });
    }
  }
  fs.writeFileSync(process.argv[2], JSON.stringify(report, null, 2) + '\n', { flag: 'wx' });
}

main().catch(error => { console.error(error); process.exitCode = 1; });
