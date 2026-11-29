'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {createRequire} = require('node:module');
// Exact package versions from cases.json, installed with the corresponding peer pin.
// @vitest/coverage-v8: 1.0.0, 2.0.0, 3.0.0, 4.0.0
// react-dropzone: 15.0.0, 17.0.0, 18.0.0, 19.0.0, 20.0.0
// stylelint-config-recommended: 14.0.0, 15.0.0, 16.0.0, 17.0.0
// react-dom: 15.0.0, 16.0.0, 17.0.0, 18.0.0, 19.0.0

function assertHeldRefusal(status, output, targetPackage, target, peer, held) {
  const lines = output.split(/\r?\n/).map(line => line.trim().replace(/^npm error /, ''));
  const found = 'Found: ' + peer + '@' + held;
  const conflict = lines.find(line => line.startsWith('peer ' + peer + '@')
    && line.endsWith(' from ' + targetPackage + '@' + target));
  assert.equal(status, 1, 'strict npm install must fail');
  assert.ok(lines.includes('code ERESOLVE') && lines.includes(found) && conflict, 'expected held peer refusal');
  return ['code ERESOLVE', found, conflict];
}

function runNode(project, file, args, expected) {
  const result = spawnSync(process.execPath, [file, ...args], {
    cwd: project, encoding: 'utf8', timeout: 90000,
  });
  if (result.error) throw result.error;
  assert.equal(result.status, expected, [result.stdout, result.stderr].join('\n'));
  return result.stdout + result.stderr;
}

function checkApp(family) {
  const project = process.cwd();
  const installed = createRequire(path.join(project, 'package.json'));
  if (family === 'react-dom' || family === 'react-dropzone') {
    const React = installed('react');
    const render = installed('react-dom/server').renderToStaticMarkup;
    const el = React.createElement;
    const source = '<input-test>';
    assert.equal(render(el('span', null, source)), '<span>&lt;input-test&gt;</span>');
    if (family === 'react-dropzone') {
      const {useDropzone} = installed('react-dropzone');
      function Picker({multiple}) {
        const {getInputProps} = useDropzone({multiple});
        return el('input', getInputProps());
      }
      const single = render(el(Picker, {multiple: false}));
      const multi = render(el(Picker, {multiple: true}));
      for (const markup of [single, multi]) assert.match(markup, /type="file"/);
      assert.doesNotMatch(single, /\smultiple(?:=|\s|>)/);
      assert.match(multi, /\smultiple(?:=|\s|>)/);
    }
  } else if (family === 'stylelint-config-recommended') {
    const pkg = installed('./node_modules/stylelint/package.json');
    const bin = path.join(project, 'node_modules/stylelint', typeof pkg.bin === 'string' ? pkg.bin : pkg.bin.stylelint);
    const args = ['--config', '.stylelintrc.json'];
    runNode(project, bin, [...args, 'valid.css'], 0);
    const config = installed('./node_modules/stylelint-config-recommended/package.json');
    const rule = config.version === '14.0.0' ? 'color-no-invalid-hex' : 'declaration-property-value-no-unknown';
    assert.match(runNode(project, bin, [...args, 'invalid.css'], 2), new RegExp(rule));
  } else if (family === '@vitest/coverage-v8') {
    runNode(project, path.join(project, 'node_modules/vitest/vitest.mjs'), ['run'], 0);
    const coverage = JSON.parse(fs.readFileSync('coverage/coverage-summary.json', 'utf8'));
    const covered = Object.entries(coverage).find(([file]) => file.replaceAll('\\', '/').endsWith('/add.mjs'));
    assert.ok(covered, 'Coverage result must include the application module');
    assert.ok(covered[1].lines.total > 0);
    assert.equal(covered[1].lines.pct, 100);
  } else {
    throw Error('Unknown fixture family: ' + family);
  }
  console.log('PASS ' + family);
}

if (require.main === module) {
  const [family, status, targetPackage, target, peer, held] = process.argv.slice(2);
  if (family === '--held') {
    const output = fs.readFileSync(0, 'utf8');
    console.log(JSON.stringify(assertHeldRefusal(Number(status), output, targetPackage, target, peer, held)));
  } else {
    checkApp(family);
  }
}

module.exports = {assertHeldRefusal};
