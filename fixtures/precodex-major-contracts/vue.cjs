'use strict';
const { assert, arm, tool, temporary, browser, profileEvidence } = require('./common.cjs');

module.exports = async function check() {
  const before = arm('vue-before'), after = arm('vue-after');
  const web = await browser();
  async function execute(profile, repair, poison = false) {
    const source = repair ? `import { createApp, h } from 'vue';
      const app = createApp({ data: () => ({ count: 0 }), render() {
        return h('button', { onClick: () => { ${poison ? '' : 'this.count += 1;'} } }, 'Count ' + this.count);
      }}); app.mount('#app'); window.dispose = () => app.unmount();` :
      `import * as module from 'vue'; const Vue = module.default;
      const app = new Vue({ data: () => ({ count: 0 }), render(h) {
        return h('button', { on: { click: () => { this.count += 1; } } }, 'Count ' + this.count);
      }}); app.$mount('#app'); window.dispose = () => { app.$destroy(); app.$el.remove(); };`;
    const temp = temporary(profile, { 'entry.js': source });
    const page = await web.newPage();
    const errors = []; page.on('pageerror', error => errors.push(error.message));
    try {
      const output = await tool('esbuild').build({ entryPoints: [temp.directory + '/entry.js'], bundle: true,
        write: false, format: 'iife', platform: 'browser', logLevel: 'silent',
        define: { 'process.env.NODE_ENV': '"production"', __VUE_OPTIONS_API__: 'true',
          __VUE_PROD_DEVTOOLS__: 'false', __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: 'false' } });
      await page.setContent('<!doctype html><div id="app"></div>');
      await page.addScriptTag({ content: output.outputFiles[0].text });
      if (errors.length) return { errors };
      await page.getByRole('button', { name: 'Count 0', exact: true }).click();
      const text = await page.getByRole('button').textContent();
      await page.evaluate(() => window.dispose());
      assert.equal(await page.getByRole('button').count(), 0, 'Unmount must remove the application');
      return { text, errors };
    } finally { await page.close(); temp.remove(); }
  }
  try {
    const baseline = await execute(before, false); assert.deepEqual(baseline, { text: 'Count 1', errors: [] });
    const held = await execute(after, false); assert.equal(held.errors.length, 1);
    assert.match(held.errors[0], /Vue is not a constructor/);
    const fixed = await execute(after, true); assert.deepEqual(fixed, baseline);
    const negative = await execute(after, true, true); assert.equal(negative.text, 'Count 0');
    return { package: 'vue', from: '2.7.16', to: '3.5.45', profiles: profileEvidence(before, after),
      browser: web.fixtureIdentity, baseline, held, repair: fixed,
      negatives: ['missing-event-mutation-does-not-increment', 'unmount-removes-button'] };
  } finally { await web.close(); }
};
