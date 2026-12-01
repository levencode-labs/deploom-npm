'use strict';
const { assert, fs, path, arm, temporary, browser, serve, profileEvidence } = require('./common.cjs');

module.exports = async function check() {
  const before = arm('vite-react-before'), after = arm('vite-react-after');
  const web = await browser();
  async function execute(profile, repair, excluded = false) {
    const vite = await profile.import('vite');
    const react = (await profile.import('@vitejs/plugin-react')).default;
    const temp = temporary(profile, {
      'index.html': '<!doctype html><div id="root"></div><script type="module" src="/entry.jsx"></script>',
      'entry.jsx': `import React, { useState } from 'react'; import { createRoot } from 'react-dom/client';
        function App() { const [count, setCount] = useState(0);
          return <button onClick={() => setCount(x => x + 1)}>{"__BABEL_LABEL__" + ' ' + count}</button>;
        } createRoot(document.querySelector('#root')).render(<App />);`,
      'consumer-plugin.cjs': `module.exports = () => ({ visitor: { StringLiteral(path) {
        if (path.node.value === '__BABEL_LABEL__') path.node.value = 'Consumer transformed';
      } } });`,
    });
    const plugin = path.join(temp.directory, 'consumer-plugin.cjs');
    const plugins = repair ? [react({ include: /entry\.jsx$/ }), (await profile.import('@rolldown/plugin-babel')).default({ plugins: [plugin], include: /entry\.jsx$/,
      ...(excluded ? { exclude: /\.jsx$/ } : {}) })] : [react({ include: /entry\.jsx$/, babel: { plugins: [plugin] } })];
    const config = { configFile: false, root: temp.directory, cacheDir: path.join(temp.directory, 'cache'),
      logLevel: 'silent', plugins, server: { host: '127.0.0.1', port: 0 }, build: { outDir: 'dist', emptyOutDir: true } };
    async function inspect(url) {
      const page = await web.newPage(); const errors = []; page.on('pageerror', error => errors.push(error.message));
      try {
        await page.goto(url); const button = page.getByRole('button'); await button.waitFor();
        const beforeClick = await button.textContent(); await button.click();
        await page.waitForFunction(() => document.querySelector('button').textContent.endsWith(' 1'));
        const afterClick = await button.textContent(); assert.deepEqual(errors, []);
        return { beforeClick, afterClick };
      } finally { await page.close(); }
    }
    try {
      const server = await vite.createServer(config); await server.listen();
      let development;
      try { development = await inspect('http://127.0.0.1:' + server.httpServer.address().port); }
      finally { await server.close(); }
      await vite.build(config);
      const preview = await serve(path.join(temp.directory, 'dist'));
      let production;
      try { production = await inspect(preview.url); } finally { await preview.close(); }
      return { development, production };
    } finally { temp.remove(); }
  }
  try {
    const expected = { beforeClick: 'Consumer transformed 0', afterClick: 'Consumer transformed 1' };
    const unchanged = { beforeClick: '__BABEL_LABEL__ 0', afterClick: '__BABEL_LABEL__ 1' };
    const baseline = await execute(before, false); assert.deepEqual(baseline, { development: expected, production: expected });
    const held = await execute(after, false); assert.deepEqual(held, { development: unchanged, production: unchanged });
    const fixed = await execute(after, true); assert.deepEqual(fixed, baseline);
    const negative = await execute(after, true, true); assert.deepEqual(negative, held);
    return { package: '@vitejs/plugin-react', from: '5.1.2', to: '6.0.1', profiles: profileEvidence(before, after),
      browser: web.fixtureIdentity, baseline, held, repair: fixed,
      negatives: ['Babel-filter-excluding-consumer-loses-transform-in-dev-and-build'] };
  } finally { await web.close(); }
};
