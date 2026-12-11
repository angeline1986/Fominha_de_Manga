import assert from 'node:assert/strict';
import test from 'node:test';
import { browserModules } from './modules.mjs';

class Element {
  constructor() {
    this.children = [];
    this.nodes = new Map();
    this.listeners = new Map();
    this.classList = { add() {}, toggle() {} };
    this.value = '';
  }
  querySelector(key) {
    if (!this.nodes.has(key)) this.nodes.set(key, new Element());
    return this.nodes.get(key);
  }
  replaceChildren(...children) { this.children = children; }
  append(...children) { this.children.push(...children); }
  after() {}
  setAttribute() {}
  addEventListener(name, callback) { this.listeners.set(name, callback); }
  removeEventListener(name) { this.listeners.delete(name); }
  click() { this.listeners.get('click')?.(); }
}

test('Sem AC filters unfinished chapters and keeps the existing page checkbox', async () => {
  const load = browserModules({ document: { createElement: () => new Element() } }, {
    '/_shared/table/table.js': `export function createTable(columns, rows) { return { rows, columns }; }`,
    '/_shared/pagination/pagination.js': `
      export function createPaginationControls() { return {}; }
      export function createPageSizeControl() { return { element: {} }; }`,
    '/_shared/progress/progress.js': `export function createJobProgress() { return { element: {}, update() {} }; }`,
  });
  const { createMergedView } = await load('/texto_off/merged/view.js');
  let submitted;
  const view = createMergedView((chapters) => { submitted = chapters; }, {
    title: 'Auto-Cleaner', mode: 'overview', pendingAcFilter: true,
  });
  const chapters = Array.from({ length: 31 }, (_, index) => ({
    chapter: String(index + 1), selectable: index !== 27,
    stages: { ac1: index < 25 },
  }));
  view.update({ status: 'ready', provider: 'mangago', manga: 'Obra', chapters });
  const controls = view.element.querySelector('.auto-merge-filters').children[0].children;
  const pending = controls.find((button) => button.textContent.startsWith('Sem AC'));
  assert.equal(pending.textContent, 'Sem AC (6)');
  pending.click();
  const table = () => view.element.querySelector('.auto-merge-results').children[0];
  assert.equal(table().rows.length, 6);
  const selectVisible = table().columns[0].header();
  selectVisible.checked = true;
  selectVisible.listeners.get('change')();
  assert.equal(view.element.querySelector('[data-execute]').disabled, false);
  view.element.querySelector('[data-execute]').click();
  assert.deepEqual(Array.from(submitted), ['26', '27', '29', '30', '31']);
  view.dispose();
});
