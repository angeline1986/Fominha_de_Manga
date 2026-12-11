import assert from 'node:assert/strict';
import test from 'node:test';
import { browserModules } from './modules.mjs';

test('Level I offers exception only for a failed transparent mask mapping', async () => {
  const calls = [], confirmations = [], summaries = [];
  const failure = '1 de 1 capítulo(s) falharam. Autorização de balões do Nível I falhou. '
    + 'Detecção transparente divergente em page-061-065.png: relatório=4 balões, máscaras=2; '
    + 'ausentes=[2, 3], inesperadas=[]/0. Nível I cancelado.';
  const load = browserModules({
    fetch: async (url, options = {}) => {
      calls.push({ url, options });
      const value = url === '/api/textoff/merged/level1/execute' ? { job: { id: 'failed-job' } }
        : url === '/api/jobs/failed-job' ? { job: { id: 'failed-job', status: 'failed',
          error: failure, progress: {}, results: [{ chapter: '4', status: 'failed', error: failure }] } }
        : url === '/api/textoff/merged/level1/exception' ? { job: { id: 'recovery-job' } }
        : { job: { id: 'recovery-job', status: 'completed', progress: {}, results: [
          { chapter: '4', status: 'ok', pages: 26, outputs: 26, masks: 26,
            exceptions: ['page-061-065.png'] },
        ] } };
      return { ok: true, async json() { return value; } };
    },
    setTimeout: (callback) => { callback(); return 1; },
    confirmations, summaries,
  }, {
    '/_app/state/context.js': `export function getContext() {
      return { provider: 'comix', manga: 'Radiant Darkness' };
    }`,
    '/_shared/messages/messages.js': `
      export async function confirmMessage(value) {
        globalThis.confirmations.push(value);
        return true;
      }
      export async function showMessage() { throw new Error('unexpected message'); }
      export async function showOperationSummary(value) { globalThis.summaries.push(value); }`,
  });
  const { createMergedExecution } = await load('/texto_off/merged/execution.js');
  const flow = createMergedExecution({ level: '1', onStatus() {}, async onComplete() {} });
  await flow.execute(['4']);
  assert.equal(confirmations[1].confirmText, 'Aplicar exceção');
  assert.match(confirmations[1].message, /sem encaminhá-la ao Nível II/);
  assert.deepEqual(JSON.parse(calls.find((call) => call.url.endsWith('/exception')).options.body), {
    provider: 'comix', manga: 'Radiant Darkness', failed_job: 'failed-job',
  });
  assert.equal(summaries[0].summary.items[0].status, 'Concluído com exceção');
  assert.equal(summaries[0].summary.items[0].warning, true);
  assert.equal(summaries[0].summary.items[0].details.find((item) => item.label === 'Imagens limpas').value, '25');
  flow.dispose();
});

test('closing the exception popup leaves the failed chapter unchanged', async () => {
  const calls = [], confirmations = [];
  const failure = 'Detecção transparente divergente em page-061-065.png: '
    + 'relatório=4 balões, máscaras=2; Nível I cancelado.';
  const load = browserModules({
    fetch: async (url) => {
      calls.push(url);
      return { ok: true, async json() { return url.endsWith('/execute')
        ? { job: { id: 'failed-job' } }
        : { job: { id: 'failed-job', status: 'failed', error: failure, progress: {},
          results: [{ chapter: '4', status: 'failed', error: failure }] } }; } };
    },
    setTimeout: (callback) => { callback(); return 1; }, confirmations,
  }, {
    '/_app/state/context.js': `export function getContext() {
      return { provider: 'comix', manga: 'Radiant Darkness' };
    }`,
    '/_shared/messages/messages.js': `
      export async function confirmMessage(value) {
        globalThis.confirmations.push(value);
        return globalThis.confirmations.length === 1;
      }
      export async function showMessage() { throw new Error('unexpected message'); }
      export async function showOperationSummary() { throw new Error('unexpected summary'); }`,
  });
  const { createMergedExecution } = await load('/texto_off/merged/execution.js');
  const flow = createMergedExecution({ level: '1', onStatus() {}, async onComplete() {} });
  await flow.execute(['4']);
  assert.equal(confirmations[1].confirmText, 'Aplicar exceção');
  assert.equal(calls.some((url) => url.endsWith('/exception')), false);
  flow.dispose();
});
