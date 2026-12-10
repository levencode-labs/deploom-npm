'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { version } = require('../package.json');

for (const file of ['README.md', 'README.ru.md']) {
  test(`offline install commands in ${file} match the CLI version`, () => {
    const guide = fs.readFileSync(path.join(__dirname, '..', file), 'utf8');
    const archives = [...guide.matchAll(/--package=\.\/([^\s]+\.tgz)/g)].map(match => match[1]);
    assert.ok(archives.includes(`levencode-deploom-${version}.tgz`));
    assert.ok(archives.includes(`deploom-darwin-arm64-${version}.tgz`));
    for (const archive of archives) assert.ok(archive.endsWith(`-${version}.tgz`), archive);
    for (const match of guide.matchAll(/releases\/tag\/npm-v([^\s)]+)/g)) assert.equal(match[1], version);
  });
}
