/** Muse Glimmer 1.5 on a custom OpenAI-style connection takes the five composer levels: Off (none), Low, Medium, High and Max (xhigh). */
import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createModelProviders } from '../server/model-providers.mjs';
import { connectionReasoningEfforts, GLIMMER_EFFORTS, LOCAL_EFFORTS } from '../server/agent/profile.mjs';
import { createMockModelApi } from './mock-model-api.mjs';

test('Muse Glimmer uses its own effort map on an effort-format connection', () => {
  const conn = { protocol: 'openai-chat', reasoningFormat: 'effort' };
  assert.equal(connectionReasoningEfforts(conn, { id: 'muse-glimmer', reasoning: true }), GLIMMER_EFFORTS);
  assert.equal(connectionReasoningEfforts(conn, { id: 'muse-glimmer', reasoning: null }), GLIMMER_EFFORTS);
  assert.deepEqual(connectionReasoningEfforts(conn, { id: 'other-model', reasoning: true }), { ...LOCAL_EFFORTS, off: 'none' });
  assert.deepEqual({ ...GLIMMER_EFFORTS }, { off: 'none', low: 'low', medium: 'medium', high: 'high', max: 'xhigh' });
});

test('the composer levels reach Muse Glimmer as none, low, medium, high and xhigh', async t => {
  const mock = await createMockModelApi();
  const directory = mkdtempSync(join(tmpdir(), 'strata-glimmer-effort-'));
  t.after(async () => { await mock.close(); rmSync(directory, { recursive: true, force: true }); });
  const service = createModelProviders({ directory });
  const connection = service.save({
    kind: 'custom', name: 'Strata Glimmer (local)', baseUrl: mock.baseUrl, protocol: 'openai-chat',
    reasoningFormat: 'effort', apiKey: 'test-key', models: [{ id: 'muse-glimmer', reasoning: true }],
  }).connections[0];
  const selection = { connectionId: connection.id, modelId: 'muse-glimmer' };
  const sent = {};
  for (const level of ['Off', 'Low', 'Medium', 'High', 'Max']) {
    await service.stream({ selection, message: 'Next question', thinking: level, onFrame: () => {} });
    sent[level] = mock.requests.at(-1).body.reasoning_effort;
  }
  assert.deepEqual(sent, { Off: 'none', Low: 'low', Medium: 'medium', High: 'high', Max: 'xhigh' });
});
