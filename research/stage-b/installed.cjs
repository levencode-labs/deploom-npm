'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createRequire} = require('node:module');

// Resolve the actual public entry first. Some packages hide package.json
// and some ESM builds put another, unnamed package.json in dist/.
function installed(base, name, version) {
  const load = createRequire(path.join(base, 'package.json'));
  let dir = path.dirname(fs.realpathSync(load.resolve(name)));
  const root = fs.realpathSync(path.join(base, 'node_modules', name));
  while (dir === root || dir.startsWith(root + path.sep)) {
    const file = path.join(dir, 'package.json');
    if (fs.existsSync(file)) {
      const pkg = JSON.parse(fs.readFileSync(file, 'utf8'));
      if (pkg.name === name) {
        assert.equal(dir, root);
        assert.equal(pkg.version, version, name);
        const lock = path.join(base, 'package-lock.json');
        if (fs.existsSync(lock)) {
          assert.equal(JSON.parse(fs.readFileSync(lock)).packages['node_modules/' + name].version, version);
        }
        console.log('INSTALLED', name, version);
        return root;
      }
    }
    dir = path.dirname(dir);
  }
  throw Error('Cannot identify installed package ' + name);
}
module.exports = installed;
if (require.main === module) installed(process.cwd(), ...process.argv.slice(2));
