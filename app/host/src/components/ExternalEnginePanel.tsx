import { useState } from 'react';
import { tr } from '../lib/i18n';
import { api } from '../lib/client';
import type { ExternalEngineState } from '../lib/external-engine';
import { Btn, Dialog, ErrorNotice } from './ui';

/** The running Glimmer engine on the Models page: what is loaded, and Unload / Load / Stop service. */
export function ExternalEnginePanel({ external, refresh }: {
    external: ExternalEngineState;
    refresh: () => void;
}) {
    const [pending, setPending] = useState<'' | 'unload' | 'load' | 'shutdown'>(''), [error, setError] = useState(''), [confirm, setConfirm] = useState(false);
    const reachable = external.reachable === true, loaded = reachable && external.loaded === true;
    const state = !reachable ? 'stopped' : external.state === 'loading' ? 'loading' : external.state === 'error' ? 'error' : loaded ? 'running' : 'unloaded';
    const status = state === 'running' ? tr('Running') : state === 'loading' ? tr('Loading…') : state === 'error' ? tr('Failed') : state === 'unloaded' ? tr('Model unloaded') : tr('Service stopped');
    const facts = [external.model, external.context ? `${external.context.toLocaleString()} tokens` : '', external.baseUrl ? `${external.baseUrl}/v1` : ''].filter(Boolean);
    async function act(kind: 'unload' | 'load' | 'shutdown') {
        setPending(kind);
        setError('');
        try {
            await api.post(`/api/external-engine/${kind}`, {});
            setConfirm(false);
            refresh();
        }
        catch (e) {
            setError(e instanceof Error ? e.message : String(e));
        }
        finally {
            setPending('');
        }
    }
    return <div className="native-external">
        <div className="native-choice__head"><span className="native-choice__label">{tr("External engine")}</span><span className="model-status">{status}</span></div>
        {facts.length ? <div className="native-external__model">{facts.map(fact => <strong key={fact} className={fact === external.model ? undefined : 'small muted'}>{fact}</strong>)}</div> : null}
        <p className="small muted">{tr("The Glimmer engine that Start-Glimmer.bat starts. Chat and the API go through it.")}</p>
        {state === 'loading' ? <p className="small muted" role="status">{tr("Loading model… this takes about half a minute.")}</p> : null}
        {state === 'stopped' ? <p className="small muted">{tr("Run Start-Glimmer.bat again to start the service.")}</p> : null}
        <div className="native-external__actions">
            {state === 'running' ? <Btn disabled={!!pending} onClick={() => void act('unload')}>{tr(pending === 'unload' ? 'Unloading…' : 'Unload model')}</Btn> : null}
            {state === 'unloaded' || state === 'error' ? <Btn variant="primary" disabled={!!pending} onClick={() => void act('load')}>{tr(pending === 'load' ? 'Loading…' : 'Load model')}</Btn> : null}
            {state !== 'stopped' ? <Btn variant="danger" disabled={!!pending} onClick={() => setConfirm(true)}>{tr('Stop service')}</Btn> : null}
        </div>
        {error ? <ErrorNotice message={error} onDismiss={() => setError('')}/> : null}
        <Dialog open={confirm} title={tr("Stop the engine service?")} onClose={() => !pending && setConfirm(false)} actions={<><Btn disabled={!!pending} onClick={() => setConfirm(false)}>{tr("Cancel")}</Btn><Btn variant="danger" disabled={!!pending} onClick={() => void act('shutdown')}>{tr(pending === 'shutdown' ? 'Stopping…' : 'Stop service')}</Btn></>}>
            <p>{tr("The engine stops and frees its graphics memory. Running replies stop. Run Start-Glimmer.bat again to bring it back.")}</p>
        </Dialog>
    </div>;
}
