'use strict';
const { assert, fs, path, arm, tool, run, temporary, success, failure, browser, profileEvidence } = require('./common.cjs');

module.exports = async function check() {
  const before = arm('typescript-before'), after = arm('typescript-after');
  const scenarios = [];
  const web = await browser();
  try {
    async function execute(profile, { repair = false, runtimeMapping = true, bundlerMapping = true, poison = false } = {}) {
      const files = {
        'package.json': JSON.stringify({ type: 'module', ...(runtimeMapping ? { imports: { '#app/*': './dist/app/*.js' } } : {}) }),
        'src/app/config.ts': `export const tag: string = ${poison ? '123' : '"consumer-alias-ok"'};`,
        'src/entry.ts': 'import { tag } from "#app/config"; console.log(tag);',
        'src/frontend.ts': 'import { tag } from "#app/config"; document.querySelector("#result")!.textContent = tag;',
        'tsconfig.json': JSON.stringify({ compilerOptions: { strict: true, module: 'NodeNext',
          moduleResolution: 'NodeNext', target: 'ES2022', rootDir: 'src', outDir: 'dist',
          noEmitOnError: true, types: [], ...(repair ? { paths: { '#app/*': ['./src/app/*.ts'] } } :
            { baseUrl: '.', paths: { '#app/*': ['src/app/*.ts'] }, ignoreDeprecations: '6.0' }) },
          include: ['src/**/*.ts'] }),
        'dist/entry.js': 'console.log("stale-output-must-not-run");',
      };
      const temp = temporary(profile, files);
      try {
        // A receiving build must clear old outputs before using exit status as an execution gate.
        fs.rmSync(path.join(temp.directory, 'dist'), { recursive: true, force: true });
        const compilerRoot = path.join(profile.directory, 'node_modules/typescript');
        const compilerManifest = JSON.parse(fs.readFileSync(path.join(compilerRoot, 'package.json')));
        const compile = run([path.join(compilerRoot, compilerManifest.bin.tsc), '-p', temp.directory, '--pretty', 'false'],
          { cwd: temp.directory });
        if (compile.status !== 0) {
          assert.equal(fs.existsSync(path.join(temp.directory, 'dist/entry.js')), false, 'Failed build left executable output');
          return { compile, noStaleOutput: true };
        }
        const emitted = fs.readFileSync(path.join(temp.directory, 'dist/entry.js'), 'utf8');
        assert.match(emitted, /#app\/config/, 'TypeScript paths must not be mistaken for a runtime rewrite');
        const runtime = run([path.join(temp.directory, 'dist/entry.js')], { cwd: temp.directory });
        let bundle;
        try {
          const result = await tool('esbuild').build({ entryPoints: [path.join(temp.directory, 'src/frontend.ts')],
            absWorkingDir: temp.directory, bundle: true, write: false, format: 'iife', platform: 'browser',
            logLevel: 'silent', ...(bundlerMapping ? { tsconfig: path.join(temp.directory, 'tsconfig.json') } :
              { tsconfigRaw: {}, conditions: [] }) });
          const page = await web.newPage();
          try {
            await page.setContent('<!doctype html><div id="result"></div>');
            await page.addScriptTag({ content: result.outputFiles[0].text });
            bundle = { status: 0, text: await page.locator('#result').textContent() };
          } finally { await page.close(); }
        } catch (error) { bundle = { status: 1, error: String(error.message) }; }
        return { compile, runtime, bundle };
      } finally { temp.remove(); }
    }
    const baseline = await execute(before);
    success(baseline.compile); success(baseline.runtime);
    assert.equal(baseline.runtime.stdout.trim(), 'consumer-alias-ok');
    assert.deepEqual(baseline.bundle, { status: 0, text: 'consumer-alias-ok' });
    scenarios.push('baseline-emitted-Node-and-browser');
    const held = await execute(after);
    failure(held.compile, /TS5102[\s\S]*baseUrl/); assert.equal(held.noStaleOutput, true);
    scenarios.push('held-removed-baseUrl');
    const fixed = await execute(after, { repair: true });
    success(fixed.compile); success(fixed.runtime); assert.equal(fixed.runtime.stdout.trim(), 'consumer-alias-ok');
    assert.deepEqual(fixed.bundle, baseline.bundle); scenarios.push('repaired-emitted-Node-and-browser');
    const runtimeNegative = await execute(after, { repair: true, runtimeMapping: false });
    success(runtimeNegative.compile); failure(runtimeNegative.runtime, /ERR_PACKAGE_IMPORT_NOT_DEFINED/);
    scenarios.push('typecheck-does-not-prove-Node-alias-resolution');
    const bundlerNegative = await execute(after, { repair: true, runtimeMapping: false, bundlerMapping: false });
    success(bundlerNegative.compile); assert.equal(bundlerNegative.bundle.status, 1);
    assert.match(bundlerNegative.bundle.error, /Could not resolve.*#app\/config/);
    scenarios.push('bundler-without-alias-rejects-import');
    const stale = await execute(after, { repair: true, poison: true });
    failure(stale.compile, /TS2322/); assert.equal(stale.noStaleOutput, true);
    scenarios.push('failed-typecheck-cannot-reuse-stale-output');
    return { package: 'typescript', from: '6.0.2', to: '7.0.2', profiles: profileEvidence(before, after),
      browser: web.fixtureIdentity, scenarios };
  } finally { await web.close(); }
};
