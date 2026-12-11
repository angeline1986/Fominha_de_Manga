import test from 'node:test';
import assert from 'node:assert/strict';
import { browserModules } from './modules.mjs';

test('Mapear and Auto-Cleaner Check load the shared mapped preview module', async () => {
  const load = browserModules();
  const mapear = await load('/texto_off/comparison/mapear_screen.js');
  const check = await load('/texto_off/comparison/check_sensitivity.js');
  assert.equal(typeof mapear.createMapearComparisonScreen, 'function');
  assert.equal(typeof check.createCheckSensitivity, 'function');
});

test('Mapear exposes Sensibilizar on a mapped candidate', async () => {
  class Node {
    constructor() {
      this.children = []; this.dataset = {}; this.style = {};
      this.events = new Map(); this.classList = { toggle() {} };
    }
    append(node) { this.children.push(node); }
    replaceChildren() { this.children = []; }
    querySelectorAll() { return []; }
    addEventListener(name, callback) { this.events.set(name, callback); }
    removeEventListener(name) { this.events.delete(name); }
    cloneNode() { return new Node(); }
  }
  const { createMapearOverlay } = await browserModules({
    document: { createElement: () => new Node() },
  })('/texto_off/comparison/mapear_overlay.js');
  const layer = new Node(), list = new Node(), selected = [];
  createMapearOverlay(layer, list, (index) => selected.push(index)).render([
    { bbox: [2, 3, 4, 5], candidate_type: 'soft_gradient' },
    { box: { left: .1, top: .2, width: .3, height: .4 },
      candidate_type: 'transparent_balloon', suggestion_id: 'suggestion-1' },
  ], 12, 12);
  assert.equal(list.children[0].children.at(-1).textContent, 'Sensibilizar');
  assert.equal(list.children[1].children.at(-1).textContent, 'Sensibilizar');
  list.children[0].events.get('click')();
  list.children[1].events.get('click')();
  assert.deepEqual(selected, [0, 1]);
});

test('Check selects the reviewed area in its sidebar', async () => {
  const selected = [], listeners = new Map();
  const mapped = { element: { scrollIntoView() {} },
    setSelection(value) { selected.push(value); }, dispose() {} };
  const panel = { querySelector: () => ({ prepend() {} }),
    addEventListener(name, callback) { listeners.set(name, callback); },
    removeEventListener(name) { listeners.delete(name); } };
  const { createCheckSensitivity } = await browserModules({ testMapped: mapped }, {
    '/texto_off/comparison/mapped_sensitivity.js':
      'export function createMappedSensitivity() { return testMapped; }',
  })('/texto_off/comparison/check_sensitivity.js');
  const draft = { dirty: false, occurrences: [{ id: 'area-1' }] };
  const check = createCheckSensitivity(panel,
    { provider: 'mangago', manga: 'Synthetic', chapter: '1' }, () => draft, () => 'page.png');
  listeners.get('click')({ target: { closest: () => ({ dataset: { sensitize: 'area-1' } }) } });
  assert.equal(selected[0].origin, 'check');
  assert.equal(selected[0].source, 'page.png');
  assert.equal(selected[0].candidate, 'area-1');
  check.dispose();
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
