import test from 'node:test';
import assert from 'node:assert/strict';
import { browserModules } from './modules.mjs';

test('the apply control belongs to the right sidebar, not the comparison toolbar', async () => {
  const load = browserModules({}, {
    '/_shared/icons/icons.js': 'export function iconMarkup() { return ""; }',
  });
  const { residuePanelMarkup } = await load('/texto_off/comparison/residue_catalog_markup.js');
  const { sensitivityMarkup } = await load('/texto_off/comparison/sensitivity.js');
  assert.match(residuePanelMarkup(false, true), /data-sensitivity-selection/);
  assert.match(residuePanelMarkup(false, true), /data-sensitivity-apply/);
  assert.doesNotMatch(residuePanelMarkup(false, false), /data-sensitivity-apply/);
  assert.doesNotMatch(sensitivityMarkup('level1'), /data-sensitivity-apply/);
});

test('select opens the right panel; apply stays there and keeps the choice after cancellation', async () => {
  const hooks = { applied: null, opened: 0, confirmed: false,
    proposal: { version: 'bound', same_as_current: false, current_sha256: 'old', candidate_sha256: 'new' } };
  const sources = {
    '/_app/api/comparison.js': `
      export async function getSensitivityProposal() { return testHooks.proposal; }
      export async function applySensitivity(payload) { testHooks.applied = payload; return { status: 'applied' }; }
    `,
    '/_shared/messages/messages.js': `export async function confirmMessage() { return testHooks.confirmed; }`,
  };
  const applyButton = { hidden: true, disabled: false, events: new Map(),
    addEventListener(name, callback) { this.events.set(name, callback); },
    removeEventListener(name) { this.events.delete(name); } };
  const note = { hidden: true, textContent: '' };
  const selectButton = { disabled: false, textContent: '', attrs: {},
    setAttribute(name, value) { this.attrs[name] = value; } };
  const panel = { querySelector(key) {
    return key === '[data-sensitivity-apply]' ? applyButton : note;
  } };
  const events = new Map();
  const root = { querySelector: () => selectButton,
    addEventListener(name, callback) { events.set(name, callback); },
    removeEventListener(name) { events.delete(name); } };
  const status = { textContent: '' };
  const { connectSensitivityApply } = await browserModules({ testHooks: hooks }, sources)(
    '/texto_off/comparison/sensitivity_apply.js');
  const action = connectSensitivityApply(root, panel, {
    provider: 'mangago', manga: 'Back To', chapter: '1',
  }, () => ({ page: { name: 'page.png', version: 'v1' }, percent: 12.5 }), status,
  () => { hooks.opened++; });
  events.get('click')({ target: { closest: () => selectButton } });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(hooks.opened, 1);
  assert.equal(applyButton.hidden, false);
  assert.equal(selectButton.textContent, 'Selecionado');
  assert.match(note.textContent, /12,5% selecionado/);
  assert.equal(note.hidden, false);
  await applyButton.events.get('click')();
  assert.equal(hooks.applied, null);
  assert.equal(applyButton.hidden, false);
  hooks.confirmed = true;
  await applyButton.events.get('click')();
  assert.equal(hooks.applied.sensitivity, '12.5');
  assert.equal(hooks.applied.version, 'bound');
  assert.equal(hooks.applied.confirmed, true);
  assert.equal(applyButton.hidden, true);
  assert.match(note.textContent, /aplicado/);
  action.dispose();
});

test('changing the page discards the sidebar selection', async () => {
  const hooks = { proposal: { version: 'bound', same_as_current: false,
    current_sha256: 'old', candidate_sha256: 'new' } };
  const sources = { '/_app/api/comparison.js': `
    export async function getSensitivityProposal() { return testHooks.proposal; }
    export async function applySensitivity() { throw new Error('unexpected apply'); }
  `, '/_shared/messages/messages.js': 'export async function confirmMessage() { return true; }' };
  const applyButton = { hidden: true, addEventListener() {}, removeEventListener() {} };
  const note = { hidden: true, textContent: '' };
  const panel = { querySelector: (key) => key === '[data-sensitivity-apply]' ? applyButton : note };
  const button = { disabled: false, textContent: '', setAttribute() {} };
  let click;
  const element = { querySelector: () => button,
    addEventListener(_name, handler) { click = handler; }, removeEventListener() {} };
  const { connectSensitivityApply } = await browserModules({ testHooks: hooks }, sources)(
    '/texto_off/comparison/sensitivity_apply.js');
  const action = connectSensitivityApply(element, panel, { provider: 'mangago', manga: 'Back To', chapter: '1' },
    () => ({ page: { name: 'page.png', version: 'v1' }, percent: 9.5 }), { textContent: '' }, () => {});
  click({ target: { closest: () => button } });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(applyButton.hidden, false);
  action.clear();
  assert.equal(applyButton.hidden, true);
  assert.equal(note.hidden, true);
  assert.equal(button.textContent, 'Selecionar');
  action.dispose();
});
