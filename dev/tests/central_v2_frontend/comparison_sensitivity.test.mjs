import test from 'node:test';
import assert from 'node:assert/strict';
import { browserModules } from './modules.mjs';

test('sensitivity belongs to each page and requests only the committed value', async () => {
  const controls = new Map();
  for (const key of ['[data-sensitivity]', '[data-sensitivity-value]',
                     '[data-sensitivity-status]', '[data-sensitivity-apply]',
                     '[data-sensitivity-selection]']) {
    controls.set(key, { value: '1', textContent: '', events: new Map(),
      addEventListener(name, handler) { this.events.set(name, handler); },
      removeEventListener(name) { this.events.delete(name); } });
  }
  const element = { querySelector: (key) => controls.get(key),
    addEventListener() {}, removeEventListener() {} };
  const panel = { querySelector: (key) => controls.get(key) };
  const input = controls.get('[data-sensitivity]');
  const value = controls.get('[data-sensitivity-value]');
  const status = controls.get('[data-sensitivity-status]');
  const calls = [];
  const slider = { clearSensitivity() { calls.push('clear'); },
    async setSensitivity(url, label) { calls.push([url, label]); } };
  const { bindSensitivity } = await browserModules()('/texto_off/comparison/sensitivity.js');
  const binding = bindSensitivity(element, slider, {
    comparisonMode: 'level1', provider: 'mangago', manga: 'Back To', chapter: '1', step: '1',
  }, panel, () => {});
  const first = { id: '0', name: 'first.png', version: 'v1' };
  const second = { id: '1', name: 'second.png', version: 'v2' };
  binding.setPage(first);
  input.value = '12.5';
  input.events.get('input')();
  assert.equal(value.textContent, '12,5%');
  assert.equal(calls.filter(Array.isArray).length, 0);
  await input.events.get('change')();
  assert.match(calls.at(-1)[0], /page=0.*version=v1.*side=sensitized.*sensitivity=12.5/);
  assert.equal(calls.at(-1)[1], '12,5%');
  assert.match(status.textContent, /confira o desenho/);
  binding.setPage(second);
  assert.equal(input.value, '1');
  binding.setPage(first);
  assert.equal(input.value, '12.5');
  binding.dispose();
  assert.equal(input.events.size, 0);
});

test('Check places page sensitivity in the comparison toolbar and requests its own preview', async () => {
  const controls = new Map();
  for (const key of ['[data-sensitivity]', '[data-sensitivity-value]',
                     '[data-sensitivity-status]', '[data-sensitivity-apply]',
                     '[data-sensitivity-selection]']) {
    controls.set(key, { value: '1', textContent: '', events: new Map(),
      addEventListener(name, handler) { this.events.set(name, handler); },
      removeEventListener(name) { this.events.delete(name); } });
  }
  const element = { querySelector: (key) => controls.get(key),
    addEventListener() {}, removeEventListener() {} };
  const panel = { querySelector: (key) => controls.get(key) };
  const calls = [];
  const slider = { clearSensitivity() {},
    async setSensitivity(url, label) { calls.push([url, label]); } };
  const load = browserModules({}, {
    '/_shared/icons/icons.js': 'export function iconMarkup() { return ""; }',
  });
  const { comparisonScreenMarkup } = await load('/texto_off/comparison/screen_template.js');
  const { comparisonModeConfig } = await load('/texto_off/comparison/model.js');
  const markup = comparisonScreenMarkup(comparisonModeConfig('check'), 'check');
  assert.match(markup, /comparison-canvas-controls[\s\S]*data-sensitivity[\s\S]*comparison-zoom/);

  const { bindSensitivity } = await browserModules()('/texto_off/comparison/sensitivity.js');
  const binding = bindSensitivity(element, slider, {
    comparisonMode: 'check', scope: 'check', provider: 'mangago', manga: 'Back To', chapter: '1', step: '1',
  }, panel, () => {});
  binding.setPage({ id: '0', name: 'page.png', version: 'check-v1' });
  controls.get('[data-sensitivity]').value = '9.5';
  await controls.get('[data-sensitivity]').events.get('change')();
  assert.match(calls[0][0], /comparisonMode=check.*scope=check.*side=sensitized.*sensitivity=9.5/);
  assert.equal(calls[0][1], '9,5%');
  binding.dispose();
});
