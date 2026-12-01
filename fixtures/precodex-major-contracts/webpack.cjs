'use strict';
const { assert, fs, path, arm, run, temporary, success, failure, browser, serve, profileEvidence } = require('./common.cjs');

module.exports = async function check() {
  const before = arm('webpack-before'), after = arm('webpack-after');
  const web = await browser();
  async function execute(profile, fallback) {
    const fixed = fallback === 'polyfill';
    const fallbackValue = fallback === 'empty' ? { path: false } : fixed ?
      { path: profile.require.resolve('path-browserify') } : undefined;
    const temp = temporary(profile, {
      'entry.js': `import path from 'path'; import asset from './asset.txt';
        document.querySelector('#result').textContent = path.join('assets', 'report');
        document.querySelector('#asset').href = asset;`,
      'asset.txt': 'retained loader asset\n',
    });
    try {
      const config = { mode: 'development', devtool: false, context: temp.directory,
        entry: './entry.js', output: { path: path.join(temp.directory, 'dist'), filename: 'app.js', hashFunction: 'sha256' },
        ...(fallbackValue ? { resolve: { fallback: fallbackValue } } : {}) };
      fs.writeFileSync(path.join(temp.directory, 'build.cjs'),
        `const webpack = require('webpack'); const config = ${JSON.stringify(config)};
        config.module = { rules: [{ test: /\\.txt$/, use: [{ loader: ${JSON.stringify(profile.require.resolve('file-loader'))},
          options: { name: '[name].[ext]', esModule: true } }] }] };
        webpack(config, (error, stats) => {
          if (error || stats.hasErrors()) { console.error(error || stats.toString({ all: false, errors: true })); process.exitCode = 1; }
          else console.log('build-ok');
        });`);
      // The pinned webpack 4.38.0 baseline predates OpenSSL 3. Keep the same
      // legacy-provider replay flag in both arms; it is not the migration fix.
      const build = run(['--openssl-legacy-provider', path.join(temp.directory, 'build.cjs')], { cwd: temp.directory });
      if (build.status !== 0) return { build };
      assert.equal(fs.readFileSync(path.join(temp.directory, 'dist/asset.txt'), 'utf8'), 'retained loader asset\n');
      fs.writeFileSync(path.join(temp.directory, 'dist/index.html'),
        '<!doctype html><div id="result"></div><a id="asset">asset</a><script src="app.js"></script>');
      const server = await serve(path.join(temp.directory, 'dist'));
      const page = await web.newPage(); const errors = []; page.on('pageerror', error => errors.push(error.message));
      try {
        await page.goto(server.url);
        const text = await page.locator('#result').textContent();
        const content = errors.length ? null : await page.locator('#asset').evaluate(async element => (await fetch(element.href)).text());
        return { build, text, asset: content, errors };
      } finally { await page.close(); await server.close(); }
    } finally { temp.remove(); }
  }
  try {
    const baseline = await execute(before); success(baseline.build);
    assert.equal(baseline.text, 'assets/report'); assert.equal(baseline.asset, 'retained loader asset\n'); assert.deepEqual(baseline.errors, []);
    const held = await execute(after); failure(held.build, /Can't resolve 'path'/);
    const fixed = await execute(after, 'polyfill'); success(fixed.build);
    assert.equal(fixed.text, baseline.text); assert.equal(fixed.asset, baseline.asset); assert.deepEqual(fixed.errors, []);
    const negative = await execute(after, 'empty'); success(negative.build);
    assert.equal(negative.errors.length, 1); assert.match(negative.errors[0], /join is not a function/);
    return { package: 'webpack', from: '4.38.0', to: '5.106.2', profiles: profileEvidence(before, after),
      browser: web.fixtureIdentity, baseline: 'build-loader-asset-and-path-behavior',
      held: 'removed-automatic-path-polyfill', repair: 'explicit-path-browserify-fallback',
      negatives: ['false-fallback-builds-but-runtime-fails'] };
  } finally { await web.close(); }
};
