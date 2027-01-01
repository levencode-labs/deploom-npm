'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');

const versions = {
  prior: ['4.35.7', '0.22.0', '1.56.0'],
  base: ['4.36.1', '0.23.0', '1.56.1'],
  target: ['5.75.5', '1.21.0', '1.57.0'],
  nearby: ['5.75.4', '1.20.0', '1.58.0'],
};
const managers = {
  npm: ['11.16.0', 'package-lock.json', ['--no-audit', '--no-fund', '--strict-peer-deps']],
  pnpm: ['10.11.0', 'pnpm-lock.yaml', ['--strict-peer-dependencies']],
  yarn: ['1.22.22', 'yarn.lock', ['--non-interactive','--registry','https://registry.npmjs.org']],
};

function manifest(arm) {
  const [query, axios, playwright] = versions[arm];
  return {name:'k1-consumer', version:'1.0.0', private:true, dependencies:{
    '@tanstack/react-query': query, axios, '@playwright/test': playwright,
    react:'18.3.1', 'react-dom':'18.3.1', typescript:'5.9.2',
  }};
}
module.exports = {manifest, versions, managers, run};
if (require.main === module) run();
function run() {
  const [root, manager, mode] = process.argv.slice(2);
  assert.ok(['discover','replay'].includes(mode));
  const [expected, lock, flags] = managers[manager];
  assert.equal(process.version, 'v24.18.0');
  assert.equal(execFileSync(manager,['--version'],{encoding:'utf8'}).trim(),expected);
  for (const arm of Object.keys(versions)) {
    const cwd = path.resolve(root, manager, arm);
    fs.mkdirSync(cwd, {recursive:true});
    const pin = path.join(__dirname,'locks',manager,arm,lock);
    const local = path.join(cwd,lock);
    fs.writeFileSync(path.join(cwd,'package.json'),JSON.stringify(manifest(arm)),{flag:'wx'});
    const args = ['install','--ignore-scripts',...flags];
    if (mode === 'replay') {
      fs.copyFileSync(pin,local);
      if (manager === 'npm') args[0]='ci';
      else args.push('--frozen-lockfile');
    }
    execFileSync(manager,args,{cwd,stdio:'inherit',timeout:180000});
    if (mode === 'discover') {
      fs.mkdirSync(path.dirname(pin),{recursive:true});
      fs.copyFileSync(local,pin,fs.constants.COPYFILE_EXCL);
    }
    assert.deepEqual(fs.readFileSync(local),fs.readFileSync(pin));
  }
}
