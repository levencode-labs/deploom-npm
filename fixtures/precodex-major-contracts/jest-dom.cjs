'use strict';
const { assert, fs, path, arm, run, temporary, success, failure, profileEvidence } = require('./common.cjs');

module.exports = async function check() {
  const before = arm('jest-dom-before'), after = arm('jest-dom-after');
  const test = `test('mounted DOM content and missing content are distinguished', () => {
    document.body.innerHTML = '<button aria-label="Save">' + (process.env.POISON_DOM ? 'Wrong' : 'Save') + '</button>';
    const button = document.querySelector('button');
    expect(button).toBeInTheDocument();
    expect(button).toHaveTextContent(/^Save$/);
    expect(button).toHaveAccessibleName('Save');
    expect(document.querySelector('a')).not.toBeInTheDocument();
    button.remove();
    expect(button).not.toBeInTheDocument();
    expect(document.body).not.toHaveTextContent('Save');
  });`;
  function execute(profile, entry, poison = false) {
    const temp = temporary(profile, { 'consumer.test.cjs': test, 'setup.cjs': `require(${JSON.stringify(entry)});` });
    try {
      return run([profile.require.resolve('jest/bin/jest'), '--runInBand', '--no-cache', '--config',
        JSON.stringify({ rootDir: temp.directory, testEnvironment: 'jsdom', testMatch: ['**/*.test.cjs'],
          setupFilesAfterEnv: [path.join(temp.directory, 'setup.cjs')] })],
      { cwd: temp.directory, env: { POISON_DOM: poison ? 'yes' : '' } });
    } finally { temp.remove(); }
  }
  success(execute(before, '@testing-library/jest-dom/extend-expect'));
  const held = execute(after, '@testing-library/jest-dom/extend-expect');
  failure(held, /Cannot find module.*extend-expect/);
  success(execute(after, '@testing-library/jest-dom'));
  const negative = execute(after, '@testing-library/jest-dom', true);
  failure(negative, /toHaveTextContent[\s\S]*Wrong/);
  return { package: '@testing-library/jest-dom', from: '5.17.0', to: '6.1.5',
    profiles: profileEvidence(before, after), baseline: 'real-jest-jsdom-matchers', held: 'removed-entry-point',
    repair: 'root-entry-with-real-dom-assertions', negatives: ['wrong-DOM-content-fails-real-Jest'] };
};
