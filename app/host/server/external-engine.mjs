/**
 * The external inference worker named by STRATA_SERVER_URL (the Glimmer engine that
 * Start-Glimmer.bat starts). The Models page reads its state through this module and can
 * unload the model (freeing graphics memory while the HTTP service stays up), load it again,
 * or stop the whole service.
 *
 * The Glimmer worker (engine/src/glimmer15/glimmer_serve.py) answers:
 *   GET  /v1/status    service "strata", model, context.native, loaded, state
 *   POST /v1/unload    closes the runner, keeps serving
 *   POST /v1/load      starts the runner again
 *   POST /v1/shutdown  closes the runner and stops the service
 */
const baseOf = raw => String(raw ?? '').trim().replace(/\/+$/, '').replace(/\/v1$/i, '');

export function createExternalEngine({ env = process.env, fetcher = fetch } = {}) {
  function headers() {
    const key = env.STRATA_SERVER_KEY?.trim();
    return key ? { authorization: `Bearer ${key}` } : {};
  }

  async function call(path, { method = 'GET', timeout = 2000 } = {}) {
    const base = baseOf(env.STRATA_SERVER_URL);
    if (!base) throw new Error('No external engine is configured.');
    let res;
    try {
      res = await fetcher(`${base}${path}`, { method, headers: headers(), signal: AbortSignal.timeout(timeout) });
    } catch (e) {
      const timedOut = e?.name === 'TimeoutError' || e?.name === 'AbortError';
      throw new Error(timedOut ? 'The engine did not answer in time.' : (e?.message || 'The engine did not answer.'));
    }
    const data = await res.json().catch(() => null);
    if (!res.ok) {
      const message = data?.error?.message ?? data?.message ?? `The engine answered ${res.status}.`;
      const failure = new Error(message);
      failure.status = res.status;
      throw failure;
    }
    return data;
  }

  /** What the Models page shows: whether an external engine is configured, whether it answers, and its model state. */
  async function status() {
    const base = baseOf(env.STRATA_SERVER_URL);
    if (!base) return { configured: false, reachable: false };
    try {
      const s = await call('/v1/status', { timeout: 1500 });
      if (!s || typeof s !== 'object' || s.service !== 'strata')
        return { configured: true, reachable: false, baseUrl: base };
      const context = s.context && typeof s.context === 'object' && Number.isFinite(s.context.native) ? s.context.native : null;
      return {
        configured: true,
        reachable: true,
        baseUrl: base,
        service: s.service,
        model: typeof s.model === 'string' && s.model ? s.model : null,
        loaded: s.loaded === true,
        state: typeof s.state === 'string' ? s.state : (s.loaded === true ? 'running' : 'unloaded'),
        context,
      };
    } catch {
      return { configured: true, reachable: false, baseUrl: base };
    }
  }

  const command = (action, timeout) => async () => {
    const data = await call(`/v1/${action}`, { method: 'POST', timeout });
    return { ok: true, action, ...(data && typeof data === 'object' ? data : {}) };
  };

  return {
    status,
    unload: command('unload', 180000),
    load: command('load', 180000),
    shutdown: command('shutdown', 15000),
  };
}
