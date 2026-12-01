'use strict';
const { assert, fs, path, arm, run, temporary, success, failure, browser, serve, profileEvidence } = require('./common.cjs');

module.exports = async function check() {
  const before = arm('angular-before'), after = arm('angular-after');
  const web = await browser();
  async function execute(profile, repair, poison = false) {
    const factory = repair ? 'createNgModule' : 'createNgModuleRef';
    const temp = temporary(profile, {
      'package.json': JSON.stringify({ private: true, type: 'module' }),
      'angular.json': JSON.stringify({ version: 1, newProjectRoot: 'projects', projects: { consumer: {
        projectType: 'application', root: '', sourceRoot: 'src', architect: { build: {
          builder: '@angular/build:application', options: { browser: 'src/main.ts', index: 'src/index.html',
            tsConfig: 'tsconfig.json', outputPath: 'dist', optimization: true, sourceMap: false,
            outputHashing: 'none', styles: [], assets: [] } } } } } }),
      'tsconfig.json': JSON.stringify({ compilerOptions: { strict: true, target: 'ES2022',
        module: 'preserve', moduleResolution: 'bundler', experimentalDecorators: true,
        skipLibCheck: true, isolatedModules: true, lib: ['ES2022', 'DOM'], useDefineForClassFields: false },
        angularCompilerOptions: { strictTemplates: true }, files: ['src/main.ts'] }),
      'src/index.html': '<!doctype html><html><head><base href="/"></head><body><app-root></app-root></body></html>',
      'src/main.ts': `import { Component, NgModule, InjectionToken, Injector, ${factory}, provideZonelessChangeDetection } from '@angular/core';
        import { bootstrapApplication } from '@angular/platform-browser';
        const TOKEN = new InjectionToken<string>('consumer-message');
        @NgModule({ providers: [{ provide: TOKEN, useValue: '${poison ? 'wrong-provider' : 'module-provider-ready'}' }] })
        class Services {}
        const services = ${factory}(Services, Injector.create({ providers: [] }));
        @Component({ selector: 'app-root', standalone: true, template: '<button (click)="count = count + 1">{{ message }} {{ count }}</button>' })
        class App { message = services.injector.get(TOKEN); count = 0; }
        bootstrapApplication(App, { providers: [provideZonelessChangeDetection()] }).catch(error => { throw error; });`,
    });
    try {
      const cli = path.join(profile.directory, 'node_modules/@angular/cli/bin/ng.js');
      const build = run([cli, 'build', 'consumer', '--no-progress'],
        { cwd: temp.directory, env: { NG_CLI_ANALYTICS: 'false' }, timeout: 180_000 });
      if (build.status !== 0) return { build };
      const server = await serve(path.join(temp.directory, 'dist/browser'));
      const page = await web.newPage(); const errors = []; page.on('pageerror', error => errors.push(error.message));
      try {
        await page.goto(server.url); const button = page.getByRole('button'); await button.waitFor();
        const initial = await button.textContent(); await button.click();
        await page.waitForFunction(() => document.querySelector('button').textContent.endsWith(' 1'));
        const clicked = await button.textContent(); assert.deepEqual(errors, []);
        return { build, initial, clicked };
      } finally { await page.close(); await server.close(); }
    } finally { temp.remove(); }
  }
  try {
    const baseline = await execute(before, false); success(baseline.build);
    assert.equal(baseline.initial, 'module-provider-ready 0'); assert.equal(baseline.clicked, 'module-provider-ready 1');
    const held = await execute(after, false); failure(held.build, /(?:TS2305|No matching export)[\s\S]*createNgModuleRef/);
    const fixed = await execute(after, true); success(fixed.build);
    assert.equal(fixed.initial, baseline.initial); assert.equal(fixed.clicked, baseline.clicked);
    const negative = await execute(after, true, true); success(negative.build);
    assert.equal(negative.initial, 'wrong-provider 0'); assert.notEqual(negative.initial, baseline.initial);
    return { package: '@angular/core', from: '21.2.17', to: '22.2.3', profiles: profileEvidence(before, after),
      browser: web.fixtureIdentity, baseline: 'CLI-AOT-build-injector-and-click',
      held: 'removed-createNgModuleRef', repair: 'createNgModule-preserves-provider-and-click',
      negatives: ['wrong-provider-builds-but-changes-visible-result'] };
  } finally { await web.close(); }
};
