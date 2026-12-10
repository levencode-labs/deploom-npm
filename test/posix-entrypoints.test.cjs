'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const { execFileSync } = require('node:child_process');

const options = { skip: process.platform === 'win32' };
const helper = path.resolve(__dirname, '../bin/posix_entrypoints.py');
const owners = {
  cffi: ['cffi-gen-src'], charset_normalizer: ['normalizer'], cvss: ['cvss_calculator'],
  deploom_mcp: ['deploom-install-skill', 'deploom-mcp', 'deploom-workspace'], httpx2: ['httpx2'],
  idna: ['idna'], jsonschema: ['jsonschema'], mcp: ['mcp'], uvicorn: ['uvicorn'],
};
const digest = data => crypto.createHash('sha256').update(data).digest('base64url');
function row(name, data) {
  return '../../../bin/' + name + ',sha256=' + digest(data) + ',' + Buffer.byteLength(data) + '\r\n';
}

function stage(t, spaces) {
  const temp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'entrypoints-')));
  t.after(() => fs.rmSync(temp, { recursive: true, force: true }));
  const root = path.join(temp, spaces ? 'long path with spaces' : 'stage');
  const bin = path.join(root, 'bin');
  const site = path.join(root, 'lib/python3.13/site-packages');
  fs.mkdirSync(bin, { recursive: true });
  const python = path.join(bin, 'python3.13');
  fs.symlinkSync(execFileSync('python3', ['-I', '-S', '-c', 'import sys; print(sys.executable)'], { encoding: 'utf8' }).trim(), python);
  const records = {};
  const prefix = spaces ? "#!/bin/sh\n'''exec' \"" + python + "\" \"$0\" \"$@\"\n' '''\n" : '#!' + python + '\n';
  for (const [owner, names] of Object.entries(owners)) {
    const info = path.join(site, owner + '-1.dist-info');
    fs.mkdirSync(info, { recursive: true });
    records[owner] = path.join(info, 'RECORD');
    let contents = '"name,with,commas",,\r\n';
    for (const name of names) {
      const script = prefix + 'import sys\nimport json\nprint(json.dumps([sys.flags.isolated, *sys.argv[1:]]))\n';
      fs.writeFileSync(path.join(bin, name), script, { mode: 0o755 });
      contents += row(name, script);
    }
    fs.writeFileSync(records[owner], contents);
  }
  for (const name of ['pip', 'idle3', 'z3', 'other']) fs.writeFileSync(path.join(bin, name), prefix);
  const run = () => execFileSync(python, ['-I', '-B', '-S', helper], { stdio: 'pipe' });
  return { root, bin, records, temp, prefix, run };
}

for (const spaces of [false, true]) {
  test('relocate pip scripts and RECORD after ' + (spaces ? 'shell' : 'direct') + ' shebangs', options, t => {
    const { root, records, temp, prefix, run } = stage(t, spaces);
    run();
    const moved = path.join(temp, "moved ' $dir");
    fs.renameSync(root, moved);
    for (const [owner, names] of Object.entries(owners)) {
      let contents = '"name,with,commas",,\r\n';
      for (const name of names) {
        const file = path.join(moved, 'bin', name);
        const data = fs.readFileSync(file, 'utf8');
        assert.ok(!data.includes(root));
        contents += row(name, data);
        if (name === 'deploom-workspace') assert.match(data, /-I -B -m deploom_mcp\.workspace_edits "\$@"/);
        else {
          const args = ['two words', '$HOME', '"', ''];
          assert.deepEqual(JSON.parse(execFileSync(file, args, { cwd: temp })), [1, ...args]);
        }
      }
      assert.equal(fs.readFileSync(path.join(moved, path.relative(root, records[owner])), 'utf8'), contents);
    }
    for (const name of ['pip', 'idle3', 'z3', 'other']) {
      assert.equal(fs.readFileSync(path.join(moved, 'bin', name), 'utf8'), prefix);
    }
  });
}

test('reject tampered or redirected entry points before modifying any files', options, t => {
  for (const kind of ['hash', 'duplicate', 'path', 'script-link', 'record-link', 'hardlink', 'foreign-interpreter']) {
    const { bin, records, temp, run } = stage(t, false);
    const script = path.join(bin, 'uvicorn');
    const record = records.uvicorn;
    const first = path.join(bin, 'cffi-gen-src');
    const before = fs.readFileSync(first);
    const original = fs.readFileSync(record, 'utf8');
    const outside = path.join(temp, 'outside');
    if (kind === 'hash') fs.appendFileSync(script, '# tampered\n');
    if (kind === 'duplicate') fs.appendFileSync(record, original);
    if (kind === 'path') fs.writeFileSync(record, original.replace('/bin/uvicorn', '/bin/../uvicorn'));
    if (kind.endsWith('link')) {
      const file = kind === 'record-link' ? record : script;
      fs.renameSync(file, outside);
      if (kind === 'hardlink') fs.linkSync(outside, file);
      else fs.symlinkSync(outside, file);
    }
    if (kind === 'foreign-interpreter') {
      const foreign = '#!/usr/bin/python3\nimport sys\n';
      fs.writeFileSync(script, foreign);
      fs.writeFileSync(record, row('uvicorn', foreign));
    }
    const retained = fs.existsSync(outside) && fs.readFileSync(outside);
    assert.throws(run, undefined, kind);
    assert.deepEqual(fs.readFileSync(first), before);
    if (retained) assert.deepEqual(fs.readFileSync(outside), retained);
  }
});
