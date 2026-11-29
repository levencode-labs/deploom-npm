#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { createRequire } = require('node:module');

function admit(root, platform = process.platform, arch = process.arch) {
  const targets = require(path.join(root, 'platform-pins.json'));
  const selector = require(path.join(root, 'package.json'));
  const target = platform + '-' + arch;
  const pin = Object.hasOwn(targets, target) ? targets[target] : null;
  if (!pin) throw Error('Unsupported DepLoom platform: ' + target);
  const resolve = createRequire(path.join(root, 'package.json')).resolve;
  let manifestPath;
  try {
    manifestPath = resolve(pin.package + '/package.json');
  } catch (error) {
    if (error.code !== 'MODULE_NOT_FOUND') throw error;
    throw Error('DepLoom platform package is missing for ' + target + '. Install the matching prepared platform archive.');
  }
  const artifact = path.dirname(manifestPath);
  const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
  if (manifest.name !== pin.package || manifest.version !== selector.version ||
      selector.optionalDependencies[pin.package] !== manifest.version ||
      JSON.stringify(manifest.os) !== JSON.stringify([platform]) ||
      JSON.stringify(manifest.cpu) !== JSON.stringify([arch])) {
    throw Error('DepLoom platform package identity mismatch');
  }
  const names = [...Object.keys(pin.files)];
  if (!names.includes('bin/deploom.cjs') || !names.includes(platform === 'win32' ? 'runtime-manifest.json' : 'posix-offline.json')) {
    throw Error('Incomplete DepLoom platform pins');
  }
  for (const name of names) {
    const parts = name.split('/');
    if (!parts.every(part => /^[a-zA-Z0-9_.-]+$/.test(part) && part !== '..' && part !== '.')) {
      throw Error('Invalid DepLoom platform pin path');
    }
    const file = path.join(artifact, ...parts);
    const info = fs.lstatSync(file);
    if (!info.isFile() || info.size > 8 * 1024 * 1024 ||
        fs.realpathSync(file) !== path.join(fs.realpathSync(artifact), ...parts)) {
      throw Error('Invalid DepLoom platform file: ' + name);
    }
    const actual = crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
    if (actual !== pin.files[name]) throw Error('DepLoom platform file digest mismatch: ' + name);
  }
  return path.join(artifact, 'bin', 'deploom.cjs');
}

module.exports = { admit };
if (require.main === module) {
  try {
    require(admit(path.dirname(__dirname)));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
