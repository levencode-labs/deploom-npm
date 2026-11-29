'use strict';

const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const { readFileSync, realpathSync, writeFileSync } = require('node:fs');
const { createRequire } = require('node:module');
const path = require('node:path');

const routerPackage = '@tanstack/react-router';
const corePackage = '@tanstack/router-core';
const versions = { before: '1.120.13', broken: '1.121.34', fixed: '1.124.2' };
const digest = (bytes, method = 'sha256', encoding = 'hex') =>
  createHash(method).update(bytes).digest(encoding);
const readJson = filename => JSON.parse(readFileSync(filename));

function packageLocation(root, installedRequire, name) {
  const entry = realpathSync(installedRequire.resolve(name));
  for (let location = path.dirname(entry); location !== root; location = path.dirname(location)) {
    const dir = path.relative(root, location);
    assert(dir && !dir.startsWith('..') && !path.isAbsolute(dir), name);
    try {
      const manifest = readJson(path.join(location, 'package.json'));
      if (manifest.name === name) return { entry, location, manifest };
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
    }
  }
  throw new Error('Installed package root missing: ' + name);
}

function verifyArchives(root, name) {
  const lockPath = path.join(root, 'package-lock.json');
  const lock = readJson(lockPath);
  assert.equal(lock.lockfileVersion, 3);
  const installedRequire = createRequire(path.join(root, 'package.json'));
  const router = packageLocation(root, installedRequire, routerPackage);
  const core = packageLocation(root, createRequire(router.entry), corePackage);
  assert.equal(router.manifest.version, versions[name]);
  const routerSlot = path.relative(root, router.location).split(path.sep).join("/");
  assert.equal(router.manifest.dependencies[corePackage], lock.packages[routerSlot].dependencies[corePackage]);
  assert.equal(typeof router.manifest.dependencies[corePackage], "string");
  if (name === 'fixed') assert.equal(core.manifest.version, '1.124.2');

  const archives = [router, core].map(({ entry, location, manifest }, index) => {
    const slot = path.relative(root, location).split(path.sep).join('/');
    const record = lock.packages[slot];
    const filename = manifest.name.split('/').pop() + '-' + manifest.version + '.tgz';
    const url = 'https://registry.npmjs.org/' + manifest.name + '/-/' + filename;
    assert.equal(record.version, manifest.version);
    assert.equal(record.resolved, url);

    const packed = readJson(path.join(root, 'pack-' + index + '.json'));
    assert.equal(packed.length, 1);
    const archive = path.join(root, 'archives', packed[0].filename);
    assert.equal(path.dirname(archive), path.join(root, 'archives'));
    assert.equal(packed[0].name, manifest.name);
    assert.equal(packed[0].version, manifest.version);
    const bytes = readFileSync(archive);
    const integrity = 'sha512-' + digest(bytes, 'sha512', 'base64');
    assert.equal(integrity, record.integrity);
    assert.equal(integrity, packed[0].integrity);
    const entryFile = path.relative(location, entry).split(path.sep).join('/');
    const files = ['package.json', entryFile];
    const verifiedEntries = {};
    for (const file of files) {
      const result = spawnSync('tar', ['-xOf', archive, 'package/' + file]);
      assert.equal(result.status, 0, result.stderr?.toString());
      assert.deepEqual(result.stdout, readFileSync(path.join(location, file)), file);
      verifiedEntries[file] = digest(result.stdout);
    }
    return { package: manifest.name, version: manifest.version, url, integrity,
      archiveSha256: digest(bytes), bytes: bytes.length, lockSlot: slot, verifiedEntries };
  });
  const held = Object.fromEntries(['react', 'react-dom', 'jsdom'].map(dependency => {
    const record = lock.packages['node_modules/' + dependency];
    return [dependency, { version: record.version, integrity: record.integrity }];
  }));
  return { lockSha256: digest(readFileSync(lockPath)), archives, held };
}

async function probe(root, mode) {
  const requireInstalled = createRequire(path.join(root, 'package.json'));
  const { JSDOM } = requireInstalled('jsdom');
  const dom = new JSDOM('<main id="recipient"></main>', { url: 'https://recipient.invalid/' });
  globalThis.window = dom.window;
  globalThis.document = dom.window.document;
  globalThis.HTMLElement = dom.window.HTMLElement;
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;

  const { act, createElement: h } = requireInstalled('react');
  const { createRoot } = requireInstalled('react-dom/client');
  const { createMemoryHistory, createRootRoute, createRoute, createRouter,
    Outlet, RouterProvider, useNavigate } = requireInstalled(routerPackage);
  let navigation;
  function Layout() {
    const navigate = useNavigate();
    return h('section', null,
      h('button', { id: 'post-link', onClick: () => { navigation = navigate({ to: '/post' }); } }, 'Open post'),
      h('button', { id: 'panel-action', onClick: () => {
        navigation = navigate({ to: mode === 'explicit' ? '/post' : '.', search: { panel: 'open' } });
      } }, 'Open panel'),
      h(Outlet));
  }

  const rootRoute = createRootRoute();
  const layout = createRoute({
    getParentRoute: () => rootRoute,
    path: '/',
    component: Layout,
    validateSearch: search => search.panel === 'open' ? { panel: 'open' } : {},
  });
  const post = createRoute({
    getParentRoute: () => layout, path: 'post',
    component: () => h('article', { id: 'post-content' }, 'Recipient post'),
  });
  const history = createMemoryHistory({ initialEntries: ['/'] });
  const router = createRouter({
    routeTree: rootRoute.addChildren([layout.addChildren([post])]),
    history,
  });
  const ui = createRoot(document.getElementById('recipient'));
  try {
    await act(async () => ui.render(h(RouterProvider, { router })));
    assert.equal(router.state.location.pathname, '/');
    await act(async () => {
      document.getElementById('post-link').click();
      assert(navigation instanceof Promise);
      await navigation;
    });
    assert.equal(router.state.location.pathname, '/post');
    assert.equal(document.getElementById('post-content')?.textContent, 'Recipient post');
    navigation = undefined;
    await act(async () => {
      document.getElementById('panel-action').click();
      assert(navigation instanceof Promise);
      await navigation;
    });
    return {
      route: router.state.location.pathname,
      history: history.location.pathname,
      search: router.state.location.search,
      visiblePost: document.getElementById('post-content')?.textContent === 'Recipient post',
    };
  } finally {
    await act(async () => ui.unmount());
    dom.window.close();
  }
}

async function main() {
  if (process.argv[2] === '--probe') {
    console.log(JSON.stringify(await probe(process.argv[3], process.argv[4])));
    return;
  }
  const stage = path.resolve(process.argv[2]);
  assert.equal(process.version, 'v24.18.0');
  assert.equal(readFileSync(path.join(stage, 'npm-version.txt'), 'utf8').trim(), '11.16.0');
  const roles = Object.fromEntries(Object.keys(versions).map(name =>
    [name, verifyArchives(path.join(stage, name), name)]));
  assert.deepEqual(roles.before.held, roles.broken.held);
  assert.deepEqual(roles.before.held, roles.fixed.held);

  function execute(name, mode) {
    const result = spawnSync(process.execPath, [__filename, '--probe', path.join(stage, name), mode],
      { encoding: 'utf8', timeout: 30000 });
    writeFileSync(path.join(stage, name + '-' + mode + '.stdout.txt'), result.stdout || '');
    writeFileSync(path.join(stage, name + '-' + mode + '.stderr.txt'), result.stderr || '');
    if (result.error) throw result.error;
    assert.equal(result.status, 0, result.stderr);
    return JSON.parse(result.stdout);
  }

  const results = {
    before: execute('before', 'dot'),
    broken: execute('broken', 'dot'),
    fixed: execute('fixed', 'dot'),
    explicitControl: execute('broken', 'explicit'),
  };
  const expected = { route: '/post', history: '/post', search: { panel: 'open' }, visiblePost: true };
  const regression = { ...expected, route: '/', history: '/', visiblePost: false };
  writeFileSync(path.join(stage, 'evidence.json'), JSON.stringify({
    issue: 'https://github.com/TanStack/router/issues/4526',
    fix: '09e152a897a558e10e81fe86505a8c56778677a6',
    release: 'https://github.com/TanStack/router/releases/tag/v1.124.2',
    scope: 'SYNTHETIC_REACT_RECIPIENT',
    lockProvenance: readFileSync(path.join(stage, 'lock-provenance.txt'), 'utf8').trim(),
    platform: process.platform, node: process.version, npm: '11.16.0',
    oracleSha256: digest(readFileSync(__filename)), roles, results,
  }, null, 2) + '\n');
  for (const name of ['before', 'fixed', 'explicitControl']) assert.deepEqual(results[name], expected, name);
  assert.deepEqual(results.broken, regression, 'only the explicit pathname regression counts');
  console.log(JSON.stringify(results));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
