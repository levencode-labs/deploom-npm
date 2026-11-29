'use strict';
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { once } = require('node:events');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const { createRequire } = require('node:module');
const { spawnSync } = require('node:child_process');

const root = path.resolve(__dirname, '..', '..');
const source = path.join(root, 'fixtures', 'next16-async-route-params');
const browserLoad = createRequire(path.join(root, 'fixtures', 'playwright-api-transitions', 'test', 'package.json'));
const { chromium } = browserLoad('pw-157');
assert.equal(browserLoad('pw-157/package.json').version, '1.57.0');
const samples = [
  ['/contacts/42?edit=1', '42 / edit'],
  ['/contacts/42', '42 / view'],
  ['/contacts/missing?edit=1', null],
];

function run(command, args, cwd) {
  const result = spawnSync(command, args, { cwd, env: process.env, stdio: 'inherit', timeout: 180000 });
  if (result.error) throw result.error;
  assert.equal(result.status, 0);
}

async function archives(stage) {
  const lock = JSON.parse(fs.readFileSync(path.join(stage, 'package-lock.json')));
  const result = {};
  for (const name of ['next', 'react', 'react-dom']) {
    const row = lock.packages['node_modules/' + name];
    const url = new URL(row.resolved);
    assert.equal(url.origin, 'https://registry.npmjs.org');
    const response = await fetch(url, { redirect: 'error', signal: AbortSignal.timeout(60000) });
    assert.equal(response.status, 200);
    const sha256 = createHash('sha256');
    const sha512 = createHash('sha512');
    let bytes = 0;
    for await (const chunk of response.body) {
      bytes += chunk.length;
      assert(bytes < 64 * 1024 * 1024);
      sha256.update(chunk); sha512.update(chunk);
    }
    assert.equal('sha512-' + sha512.digest('base64'), row.integrity);
    result[name] = { version: row.version, url: url.href, bytes, sha256: sha256.digest('hex'), integrity: row.integrity };
  }
  return result;
}

async function probe(stage, mode, report) {
  const load = createRequire(path.join(stage, 'package.json'));
  process.env.FIXTURE_AWAIT_PARAMS = mode === 'repair' ? '1' : '0';
  const app = load('next')({ dev: false, dir: stage, hostname: '127.0.0.1' });
  await app.prepare();
  const server = http.createServer(app.getRequestHandler());
  let browser;
  try {
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    const origin = 'http://127.0.0.1:' + server.address().port;
    browser = await chromium.launch({ headless: true });
    const observations = [];
    for (const [route, label] of samples) {
      const expected = mode === 'held' ? null : label;
      const page = await browser.newPage();
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      const response = await page.goto(origin + route, { waitUntil: 'load', timeout: 30000 });
      assert.equal(response.status(), expected === null ? 404 : 200);
      const serverHtml = await response.text();
      if (expected !== null) {
        assert(serverHtml.includes('<main id="answer">' + expected + '</main>'));
        const button = page.getByRole('button', { name: 'Count 0' });
        await button.click({ timeout: 10000 });
        await page.getByRole('button', { name: 'Count 1' }).waitFor({ timeout: 10000 });
        assert.equal(await page.locator('#answer').textContent(), expected);
      } else {
        assert.equal(await page.locator('#answer').count(), 0);
        assert.equal(await page.getByRole('button', { name: 'Count 0' }).count(), 0);
      }
      assert.deepEqual(errors, []);
      observations.push({ route, status: response.status(), serverLabel: expected, clickVerified: expected !== null });
      await page.close();
    }
    fs.writeFileSync(report, JSON.stringify({ mode, chromium: browser.version(), observations }, null, 2) + '\n', {flag:'wx'});
  } finally {
    if (browser) await browser.close();
    const closed = once(server, 'close');
    server.close(); server.closeAllConnections();
    await closed;
    await app.close();
  }
}

async function main() {
  if (process.argv[2] === '--probe') return probe(process.argv[3], process.argv[4], process.argv[5]);
  const out = path.resolve(process.argv[2]);
  fs.mkdirSync(out);
  const digest = {};
  for (const variant of ['before', 'after']) {
    const stage = path.join(out, variant);
    // Existing donor check builds the original project before this independent receiving copy.
    fs.cpSync(path.join(source, variant), stage, {
      recursive: true,
      filter: file => !['node_modules', '.next'].includes(path.basename(file)),
    });
    const route = path.join(stage, 'app', 'contacts', '[id]', 'page.js');
    const received = fs.readFileSync(route, 'utf8');
    const marker = '<main id="answer">{display}</main>';
    assert.equal(received.split(marker).length, 2);
    fs.writeFileSync(route, "import Counter from '../../counter';\n" + received.replace(marker, '<>' + marker + '<Counter /></>'));
    fs.copyFileSync(path.join(__dirname, 'counter.js'), path.join(stage, 'app', 'counter.js'));
    const npm = process.env.npm_execpath;
    assert(npm && path.isAbsolute(npm), 'supply the exact native npm-cli.js');
    run(process.execPath, [npm, 'ci', '--ignore-scripts', '--no-audit', '--no-fund', '--engine-strict', '--strict-peer-deps'], stage);
    const next = createRequire(path.join(stage, 'package.json')).resolve('next/dist/bin/next');
    run(process.execPath, [next, 'build'], stage);
    digest[variant] = await archives(stage);
    for (const mode of variant === 'before' ? ['baseline'] : ['held', 'repair']) {
      run(process.execPath, [__filename, '--probe', stage, mode, path.join(out, mode + '.json')], stage);
    }
  }
  fs.writeFileSync(path.join(out, 'archives.json'), JSON.stringify(digest, null, 2) + '\n', {flag:'wx'});
}
main().catch(error => { console.error(error); process.exitCode = 1; });
