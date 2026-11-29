import { expect, test, vi } from 'vitest';
import { load } from './value.js';
import { label } from './label.js';

vi.mock('./value.js');

test('renders the Vite-transformed value after a real browser interaction', () => {
  const action = document.createElement('button');
  const output = document.createElement('output');
  action.onclick = () => { output.textContent = label + ':' + (load() ?? 'no mock value'); };
  document.body.append(action, output);
  try {
    action.click();
    expect(output.textContent).toBe('from-vite-plugin:service-value');
    expect(load).toHaveBeenCalledExactlyOnceWith();
    expect(navigator.userAgent).toMatch(/Chrom(e|ium)/);
  } finally {
    action.remove();
    output.remove();
  }
});
