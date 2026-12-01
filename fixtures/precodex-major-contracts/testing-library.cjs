'use strict';
const { assert, path, arm, run, tool, profileEvidence } = require('./common.cjs');

module.exports = async function check() {
  const before = arm('testing-library-before'), held = arm('testing-library-held'), after = arm('testing-library-after');
  const jsdom = tool.resolve('jsdom');
  const source = `const assert = require('node:assert/strict');
    const { JSDOM } = require(${JSON.stringify(jsdom)});
    const dom = new JSDOM('<!doctype html><html><body></body></html>', { url: 'http://localhost/' });
    global.window = dom.window; global.document = dom.window.document;
    global.HTMLElement = dom.window.HTMLElement; global.MutationObserver = dom.window.MutationObserver;
    global.IS_REACT_ACT_ENVIRONMENT = true;
    const React = require('react');
    const { render, screen, fireEvent, cleanup } = require('@testing-library/react');
    function Counter() {
      const [count, setCount] = React.useState(0);
      return React.createElement('button', { onClick: () => setCount(x => x + 1) }, 'Count ' + count);
    }
    render(React.createElement(Counter));
    const button = screen.getByRole('button', { name: 'Count 0' });
    fireEvent.click(button);
    assert.equal(screen.getByRole('button', { name: 'Count 1' }).textContent, 'Count 1');
    assert.equal(screen.queryByRole('button', { name: 'Count 0' }), null);
    assert.throws(() => screen.getByRole('button', { name: 'Missing' }), /Unable to find/);
    cleanup(); assert.equal(document.body.textContent, '');
    dom.window.close(); console.log('render-query-click-cleanup');`;
  const execute = profile => run(['-e', source], { cwd: profile.directory });
  const old = execute(before); assert.equal(old.status, 0, old.stderr);
  const broken = execute(held); assert.equal(broken.status, 1);
  assert.match(broken.stderr, /Cannot find module '@testing-library\/dom'/);
  const fixed = execute(after); assert.equal(fixed.status, 0, fixed.stderr);
  assert.equal(old.stdout, fixed.stdout);
  return { package: '@testing-library/react', from: '15.0.7', to: '16.3.3',
    profiles: profileEvidence(before, held, after), baseline: 'render-query-click-cleanup',
    held: 'peer-omitted-install-cannot-load-DOM', repair: 'explicit-DOM-peer-restores-consumer',
    negatives: ['missing-DOM-peer', 'absent-button-query', 'old-label-after-click'] };
};
