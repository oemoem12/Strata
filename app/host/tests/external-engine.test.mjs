import test from 'node:test';
import assert from 'node:assert/strict';
import { createExternalEngine } from '../server/external-engine.mjs';

const reply = (body, status = 200) => ({ ok: status >= 200 && status < 300, status, json: async () => body });

test('without STRATA_SERVER_URL the external engine is not configured and commands refuse', async () => {
  const engine = createExternalEngine({ env: {}, fetcher: async () => { throw new Error('must not be called'); } });
  assert.deepEqual(await engine.status(), { configured: false, reachable: false });
  await assert.rejects(engine.unload(), /No external engine is configured/);
});

test('status reports the adopted worker, its model, context and loaded state', async () => {
  const seen = [];
  const engine = createExternalEngine({
    env: { STRATA_SERVER_URL: 'http://127.0.0.1:18000/v1/', STRATA_SERVER_KEY: 'k' },
    fetcher: async (url, init) => { seen.push([url, init.method, init.headers.authorization]); return reply({ service: 'strata', model: 'muse-glimmer', context: { native: 131072 }, loaded: true, state: 'running' }); },
  });
  assert.deepEqual(await engine.status(), {
    configured: true, reachable: true, baseUrl: 'http://127.0.0.1:18000', service: 'strata',
    model: 'muse-glimmer', loaded: true, state: 'running', context: 131072,
  });
  assert.deepEqual(seen, [['http://127.0.0.1:18000/v1/status', 'GET', 'Bearer k']]);
});

test('an unreachable worker or another service is reported as configured but not reachable', async () => {
  const down = createExternalEngine({ env: { STRATA_SERVER_URL: 'http://127.0.0.1:18000' }, fetcher: async () => { throw new Error('connect ECONNREFUSED'); } });
  assert.deepEqual(await down.status(), { configured: true, reachable: false, baseUrl: 'http://127.0.0.1:18000' });
  const other = createExternalEngine({ env: { STRATA_SERVER_URL: 'http://127.0.0.1:18000' }, fetcher: async () => reply({ service: 'other' }) });
  assert.deepEqual(await other.status(), { configured: true, reachable: false, baseUrl: 'http://127.0.0.1:18000' });
});

test('load, unload and shutdown POST to the worker and keep its answer', async () => {
  const seen = [];
  const engine = createExternalEngine({
    env: { STRATA_SERVER_URL: 'http://127.0.0.1:18000' },
    fetcher: async (url, init) => { seen.push([url, init.method, init.headers.authorization]); return reply({}); },
  });
  assert.deepEqual(await engine.unload(), { ok: true, action: 'unload' });
  assert.deepEqual(await engine.load(), { ok: true, action: 'load' });
  assert.deepEqual(await engine.shutdown(), { ok: true, action: 'shutdown' });
  assert.deepEqual(seen, [
    ['http://127.0.0.1:18000/v1/unload', 'POST', undefined],
    ['http://127.0.0.1:18000/v1/load', 'POST', undefined],
    ['http://127.0.0.1:18000/v1/shutdown', 'POST', undefined],
  ]);
});

test('an engine refusal carries the engine message and status', async () => {
  const engine = createExternalEngine({
    env: { STRATA_SERVER_URL: 'http://127.0.0.1:18000' },
    fetcher: async () => reply({ error: { message: 'runner failed to initialize', code: 503 } }, 503),
  });
  await assert.rejects(engine.load(), error => error.message === 'runner failed to initialize' && error.status === 503);
});
