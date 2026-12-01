'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { createRequire } = require('node:module');
const { pathToFileURL } = require('node:url');
const { createHash } = require('node:crypto');
const http = require('node:http');
const root = __dirname;
const tool = createRequire(path.join(root, 'tools/package.json'));
const sha256 = value => createHash('sha256').update(value).digest('hex');

function arm(name) {
  const directory = path.join(root, name);
  const requireArm = createRequire(path.join(directory, 'package.json'));
  const manifest = JSON.parse(fs.readFileSync(path.join(directory, 'package.json')));
  const lock = JSON.parse(fs.readFileSync(path.join(directory, 'package-lock.json')));
  for (const [name, version] of Object.entries(manifest.dependencies)) {
    assert.equal(lock.packages['node_modules/' + name].version, version, name + ' lock pin');
    const installed = JSON.parse(fs.readFileSync(path.join(directory, 'node_modules', name, 'package.json')));
    assert.equal(installed.version, version, name + ' installed pin');
  }
  return { directory, require: requireArm, dependencies: manifest.dependencies,
    import: name => import(pathToFileURL(requireArm.resolve(name)).href),
    lockSha256: sha256(fs.readFileSync(path.join(directory, 'package-lock.json'))) };
}

function run(argv, { cwd, env = {}, timeout = 120_000 } = {}) {
  const result = spawnSync(process.execPath, argv, { cwd, env: { ...process.env, ...env },
    encoding: 'utf8', timeout, maxBuffer: 8 * 1024 * 1024 });
  assert.ifError(result.error);
  assert.equal(result.signal, null, result.stderr);
  return { status: result.status, stdout: result.stdout, stderr: result.stderr };
}

function temporary(profile, files) {
  const directory = fs.mkdtempSync(path.join(profile.directory, '.run-'));
  for (const [name, body] of Object.entries(files)) {
    const destination = path.join(directory, name);
    fs.mkdirSync(path.dirname(destination), { recursive: true });
    fs.writeFileSync(destination, body);
  }
  return { directory, remove: () => fs.rmSync(directory, { recursive: true, force: true }) };
}

function success(result) { assert.equal(result.status, 0, result.stdout + result.stderr); }
function failure(result, pattern) {
  assert.notEqual(result.status, 0, 'Negative control unexpectedly passed');
  assert.match(result.stdout + result.stderr, pattern);
}

async function browser() {
  const { chromium } = tool('playwright');
  // Playwright 1.56.1 uses this distribution for its default headless launch.
  // Resolve the pinned registry explicitly, so the digest is of the launched
  // headless shell rather than the separate full Chromium executable.
  const registryPath = path.join(path.dirname(tool.resolve('playwright-core/package.json')), 'lib/server/registry/index.js');
  const executablePath = tool(registryPath).registry.findExecutable('chromium-headless-shell').executablePath();
  const handle = await chromium.launch({ headless: true, executablePath });
  const hash = createHash('sha256');
  for await (const chunk of fs.createReadStream(executablePath)) hash.update(chunk);
  Object.defineProperty(handle, 'fixtureIdentity', { value: {
    name: 'Chromium', distribution: 'chromium-headless-shell', version: handle.version(),
    playwright: tool('playwright/package.json').version, binarySha256: hash.digest('hex'),
  } });
  return handle;
}

function profileEvidence(...profiles) {
  return profiles.map(profile => ({ dependencies: profile.dependencies, lockSha256: profile.lockSha256 }));
}

async function serve(directory) {
  const server = http.createServer((request, response) => {
    const relative = new URL(request.url, 'http://localhost').pathname;
    const file = path.resolve(directory, '.' + (relative === '/' ? '/index.html' : relative));
    if (!file.startsWith(path.resolve(directory) + path.sep)) { response.writeHead(403); response.end(); return; }
    try {
      const body = fs.readFileSync(file);
      response.setHeader('content-type', file.endsWith('.html') ? 'text/html' :
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/plain');
      response.end(body);
    } catch { response.writeHead(404); response.end(); }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  return { url: 'http://127.0.0.1:' + server.address().port,
    close: () => new Promise(resolve => server.close(resolve)) };
}

module.exports = { assert, fs, path, root, tool, sha256, arm, run, temporary, success, failure, browser, serve, profileEvidence };
