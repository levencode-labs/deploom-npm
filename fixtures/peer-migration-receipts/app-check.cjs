'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {createRequire} = require('node:module');
const project = process.cwd();
const installed = createRequire(path.join(project, 'package.json'));
const family = process.argv[2];

function runNode(file, args, expected) {
  const result = spawnSync(process.execPath, [file, ...args], {
    cwd: project, encoding: 'utf8', timeout: 90000,
  });
  if (result.error) throw result.error;
  assert.equal(result.status, expected, [result.stdout, result.stderr].join('\n'));
  return result.stdout + result.stderr;
}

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
  runNode(bin, [...args, 'valid.css'], 0);
  assert.match(runNode(bin, [...args, 'invalid.css'], 2), /color-no-invalid-hex/);
} else if (family === '@vitest/coverage-v8') {
  runNode(path.join(project, 'node_modules/vitest/vitest.mjs'), ['run', '--coverage', '--coverage.reporter=json-summary'], 0);
  const coverage = JSON.parse(fs.readFileSync('coverage/coverage-summary.json', 'utf8'));
  const covered = Object.entries(coverage).find(([file]) => file.replaceAll('\\', '/').endsWith('/add.mjs'));
  assert.ok(covered, 'Coverage result must include the application module');
  assert.ok(covered[1].lines.total > 0);
  assert.equal(covered[1].lines.pct, 100);
} else {
  throw Error('Unknown fixture family: ' + family);
}
console.log('PASS ' + family);
