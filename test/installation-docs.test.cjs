'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { os, version } = require('../package.json');
const macOSVersion = '0.2.48';

for (const file of ['README.md', 'README.ru.md']) {
  test(`offline install commands in ${file} match the CLI version`, () => {
    assert.deepEqual(os, ['win32', 'linux']);
    const guide = fs.readFileSync(path.join(__dirname, '..', file), 'utf8');
    const archives = [...guide.matchAll(/--package=\.\/([^\s]+\.tgz)/g)].map(match => match[1]);
    assert.ok(archives.includes(`levencode-deploom-${version}.tgz`));
    assert.ok(archives.includes(`deploom-linux-x64-${version}.tgz`));
    assert.ok(archives.includes(`deploom-darwin-arm64-${macOSVersion}.tgz`));
    for (const archive of archives) {
      const expected = archive.startsWith('deploom-darwin-arm64-') ? macOSVersion : version;
      assert.ok(archive.endsWith(`-${expected}.tgz`), archive);
    }
    assert.ok(guide.includes(`--package=@levencode/deploom@${macOSVersion} -- deploom setup codex`));
    assert.ok(guide.includes(`/releases/tag/npm-v${macOSVersion})`));
    for (const match of guide.matchAll(/releases\/tag\/npm-v([^\s)]+)/g)) assert.ok([version, macOSVersion].includes(match[1]));
  });
}
