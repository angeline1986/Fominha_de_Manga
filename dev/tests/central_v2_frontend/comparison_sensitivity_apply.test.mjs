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
  assert.match(residuePanelMarkup(true, true), /data-sensitivity-apply/);
  assert.doesNotMatch(residuePanelMarkup(true, true), /data-check-sensitize/);
  assert.match(residuePanelMarkup(true, true), /comparison-sensitivity-final" hidden/);
  assert.ok(residuePanelMarkup(true, true).indexOf('comparison-sensitivity-final')
    < residuePanelMarkup(true, true).indexOf('comparison-residue-layers'));
  assert.doesNotMatch(residuePanelMarkup(false, false), /data-sensitivity-apply/);
  assert.doesNotMatch(sensitivityMarkup('level1'), /data-sensitivity-apply/);
  assert.doesNotMatch(sensitivityMarkup('check'), /data-sensitivity-apply/);
});

test('Check sends its page mode when selecting and applying from the sidebar', async () => {
  const hooks = { proposed: [], applied: null, proposal: {
    version: 'check-bound', same_as_current: false, current_sha256: 'old', candidate_sha256: 'new',
  } };
  const sources = { '/_app/api/comparison.js': `
    export async function getSensitivityProposal(payload) { testHooks.proposed.push(payload); return testHooks.proposal; }
    export async function applySensitivity(payload) { testHooks.applied = payload; return { status: 'applied' }; }
  ` };
  const applyButton = { hidden: true, disabled: false, events: new Map(),
    addEventListener(name, callback) { this.events.set(name, callback); },
    removeEventListener(name) { this.events.delete(name); } };
  const note = { hidden: true, textContent: '' };
  const checkSection = { hidden: true };
  const selectButton = { disabled: false, textContent: '', setAttribute() {} };
  const panel = { querySelector: (key) => key === '[data-sensitivity-apply]' ? applyButton
    : key === '.comparison-sensitivity-final' ? checkSection : note };
  const events = new Map();
  const root = { querySelector: () => selectButton,
    addEventListener(name, callback) { events.set(name, callback); },
    removeEventListener(name) { events.delete(name); } };
  const { connectSensitivityApply } = await browserModules({ testHooks: hooks }, sources)(
    '/texto_off/comparison/sensitivity_apply.js');
  const action = connectSensitivityApply(root, panel, {
    comparisonMode: 'check', provider: 'mangago', manga: 'Back To', chapter: '1',
  }, () => ({ page: { name: 'page.png', version: 'check-v1' }, percent: 9.5 }),
  { textContent: '' }, () => {});
  events.get('click')({ target: { closest: () => selectButton } });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(hooks.proposed[0].mode, 'check');
  assert.equal(applyButton.hidden, false);
  assert.equal(checkSection.hidden, false);
  await applyButton.events.get('click')();
  assert.equal(hooks.applied.mode, 'check');
  assert.equal(hooks.applied.version, 'check-bound');
  assert.equal(checkSection.hidden, false);
  action.dispose();
});

test('select opens the right panel and apply publishes without a popup', async () => {
  const hooks = { applied: null, opened: 0,
    proposal: { version: 'bound', same_as_current: false, current_sha256: 'old', candidate_sha256: 'new' } };
  const sources = {
    '/_app/api/comparison.js': `
      export async function getSensitivityProposal() { return testHooks.proposal; }
      export async function applySensitivity(payload) { testHooks.applied = payload; return { status: 'applied' }; }
    `,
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
  assert.equal(hooks.applied, null);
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
  ` };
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
