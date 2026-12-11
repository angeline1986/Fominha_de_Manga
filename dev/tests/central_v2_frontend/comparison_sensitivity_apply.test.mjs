import test from 'node:test';
import assert from 'node:assert/strict';
import { browserModules } from './modules.mjs';

test('select reviews both full pages before applying the sensitized result', async () => {
  const hooks = { applied: null, view: null };
  const sources = {
    '/_app/api/comparison.js': `
      export async function getSensitivityProposal() { return testHooks.proposal; }
      export async function applySensitivity(payload) { testHooks.applied = payload; return { status: 'applied' }; }
    `,
    '/_shared/messages/messages.js': 'export async function confirmMessage() { return true; }',
    '/texto_off/laboratorio/final_review_view.js': `
      export function createFinalReviewView() {
        const events = new Map();
        const dialog = { open: false, querySelector() { return { textContent: '' }; },
          addEventListener(name, callback) { events.set(name, callback); },
          showModal() { this.open = true; },
          close() { this.open = false; events.get('close')?.(); } };
        const image = () => ({ set src(value) { this.url = value; queueMicrotask(() => this.onload?.()); } });
        const button = () => ({ disabled: false, textContent: '', attrs: {},
          addEventListener(name, callback) { this[name] = callback; },
          setAttribute(name, value) { this.attrs[name] = value; } });
        const view = { dialog, page: {}, status: {}, current: image(), candidate: image(),
          select: button(), close: button(), cancel: button(), dispose() { this.disposed = true; } };
        testHooks.view = view;
        return view;
      }
    `,
  };
  hooks.proposal = { version: 'bound', same_as_current: false,
    current_image_url: '/current', candidate_image_url: '/candidate' };
  const applyButton = { hidden: true, disabled: false, events: new Map(),
    addEventListener(name, callback) { this.events.set(name, callback); },
    removeEventListener(name) { this.events.delete(name); } };
  const selectButton = { disabled: false, textContent: '', attrs: {},
    setAttribute(name, value) { this.attrs[name] = value; } };
  const events = new Map();
  const root = { querySelector(key) {
    return key === '[data-sensitivity-apply]' ? applyButton : selectButton;
  }, addEventListener(name, callback) { events.set(name, callback); },
  removeEventListener(name) { events.delete(name); } };
  const status = { textContent: '' };
  const { connectSensitivityApply } = await browserModules({ testHooks: hooks, queueMicrotask }, sources)(
    '/texto_off/comparison/sensitivity_apply.js');
  const action = connectSensitivityApply(root, {
    provider: 'mangago', manga: 'Back To', chapter: '1',
  }, () => ({ page: { name: 'page.png', version: 'v1' }, percent: 12.5 }), status);
  events.get('click')({ target: { closest: () => selectButton } });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(hooks.view.current.url, '/current');
  assert.equal(hooks.view.candidate.url, '/candidate');
  assert.equal(hooks.view.select.disabled, false);
  hooks.view.select.click();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(applyButton.hidden, false);
  await applyButton.events.get('click')();
  assert.equal(hooks.applied.sensitivity, '12.5');
  assert.equal(hooks.applied.version, 'bound');
  assert.equal(hooks.applied.confirmed, true);
  assert.equal(applyButton.hidden, true);
  assert.match(status.textContent, /aplicado/);
  action.dispose();
});
