import { defineConfig } from 'vitest/config';
import { playwright } from '@vitest/browser-playwright';

export default defineConfig({
  plugins: [{
    name: 'fixture-value-transform',
    transform(source, id) {
      if (id.split(/[?#]/, 1)[0].endsWith('/label.js')) return source.replace('UNCOMPILED', 'from-vite-plugin');
    },
  }],
  test: {
    api: { host: '127.0.0.1' },
    browser: { enabled: true, headless: true, provider: playwright(), instances: [{ browser: 'chromium' }] },
  },
});
