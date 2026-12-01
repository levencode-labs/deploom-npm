'use strict';
const { assert, arm, run, profileEvidence } = require('./common.cjs');

module.exports = async function check() {
  const before = arm('babel-before'), after = arm('babel-after');
  const loader = profile => run(['--no-require-module', '-e',
    "const babel = require('@babel/core'); if (typeof babel.transformSync !== 'function') process.exit(2);"],
  { cwd: profile.directory });
  success(loader(before));
  const held = loader(after);
  assert.equal(held.status, 1);
  assert.match(held.stderr, /ERR_REQUIRE_ESM/);
  const source = 'export const answer = (value) => value + 1; export const marker = "__CONSUMER_LABEL__";';
  async function transform(profile, repair, omitConsumer = false, omitArrow = false) {
    const babel = repair ? await profile.import('@babel/core') : profile.require('@babel/core');
    const arrows = repair ? (await profile.import('@babel/plugin-transform-arrow-functions')).default :
      profile.require('@babel/plugin-transform-arrow-functions');
    const modules = repair ? (await profile.import('@babel/plugin-transform-modules-commonjs')).default :
      profile.require('@babel/plugin-transform-modules-commonjs');
    const consumer = () => ({ visitor: { StringLiteral(node) {
      if (node.node.value === '__CONSUMER_LABEL__') node.node.value = 'translated-by-consumer';
    } } });
    const plugins = [...(omitArrow ? [] : [arrows]), modules, ...(omitConsumer ? [] : [consumer])];
    const output = babel.transformSync(source, { babelrc: false, configFile: false, plugins });
    assert.ok(output && output.code);
    return output.code;
  }
  function verify(code) {
    assert.doesNotMatch(code, /=>/, 'The configured target requires transformed arrows');
    const result = run(['-e', code + '\nconsole.log(JSON.stringify([exports.answer(41), exports.marker]));']);
    success(result);
    assert.deepEqual(JSON.parse(result.stdout), [42, 'translated-by-consumer']);
  }
  const oldOutput = await transform(before, false), fixedOutput = await transform(after, true);
  verify(oldOutput); verify(fixedOutput);
  const noArrow = await transform(after, true, false, true);
  assert.throws(() => verify(noArrow), /configured target requires transformed arrows/);
  const noConsumer = await transform(after, true, true);
  assert.throws(() => verify(noConsumer), /deep-equal/);
  return { package: '@babel/core', from: '7.0.0', to: '8.0.0',
    profiles: profileEvidence(before, after), baseline: 'transform-and-execute',
    held: 'ERR_REQUIRE_ESM', repair: 'ESM import, pinned transforms and executed output',
    negatives: ['missing-arrow-transform', 'missing-consumer-transform'] };
};

function success(result) { assert.equal(result.status, 0, result.stdout + result.stderr); }
