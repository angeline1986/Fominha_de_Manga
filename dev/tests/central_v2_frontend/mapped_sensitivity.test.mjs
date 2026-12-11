import test from 'node:test';
import assert from 'node:assert/strict';
import { browserModules } from './modules.mjs';

test('Mapear and Sommelier review load the shared mapped preview module', async () => {
  const load = browserModules();
  const mapear = await load('/texto_off/comparison/mapear_screen.js');
  const sommelier = await load('/texto_off/sommelier/review.js');
  assert.equal(typeof mapear.createMapearComparisonScreen, 'function');
  assert.equal(typeof sommelier.renderBubbleSommelierReview, 'function');
});

test('mapped balloon preview enables Apply only after both crops load', async () => {
  const hooks = { applied: null, proposals: [] };
  const proposal = { version: 'bound', can_apply: true, same_as_current: false,
    current_image_url: '/current', candidate_image_url: '/candidate' };
  const sources = { '/_app/api/comparison.js': `
    export async function getMappedSensitivityProposal(payload) {
      testHooks.proposals.push(payload); return testHooks.proposal;
    }
    export async function applyMappedSensitivity(payload) {
      testHooks.applied = payload; return { status: 'applied' };
    }
  ` };
  hooks.proposal = proposal;
  const controls = new Map();
  function control(key) {
    if (controls.has(key)) return controls.get(key);
    const node = { hidden: true, value: '1', textContent: '', disabled: false, events: new Map(),
      addEventListener(name, callback) { this.events.set(name, callback); },
      removeEventListener(name) { this.events.delete(name); },
      removeAttribute() {},
      set src(url) { this.url = url; queueMicrotask(() => this.onload?.()); } };
    controls.set(key, node);
    return node;
  }
  const root = { hidden: true, className: '', querySelector: control, innerHTML: '' };
  const { createMappedSensitivity } = await browserModules({ testHooks: hooks,
    document: { createElement: () => root }, queueMicrotask }, sources)(
    '/texto_off/comparison/mapped_sensitivity.js');
  const mapped = createMappedSensitivity({ provider: 'mangago', manga: 'Synthetic', chapter: '1' });
  mapped.setSelection({ origin: 'sommelier', source: 'page.png', candidate: 'page-bubble-01' });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(root.hidden, false);
  assert.equal(control('[data-current]').url, '/current');
  assert.equal(control('[data-candidate]').url, '/candidate');
  assert.equal(control('[data-apply]').hidden, false);
  control('[data-percent]').value = '9.5';
  control('[data-percent]').events.get('input')();
  assert.equal(control('[data-apply]').hidden, true);
  control('[data-percent]').events.get('change')();
  await new Promise((resolve) => setImmediate(resolve));
  await control('[data-apply]').events.get('click')();
  assert.equal(hooks.applied.sensitivity, '9.5');
  assert.equal(hooks.applied.candidate, 'page-bubble-01');
  assert.equal(hooks.applied.confirmed, true);
  assert.match(control('[data-status]').textContent, /preservada/);
  mapped.dispose();
});
