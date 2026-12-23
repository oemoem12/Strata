import { useCallback, useEffect, useState } from 'react';
import { api } from './client';

/** The external engine named by STRATA_SERVER_URL (the Glimmer worker Start-Glimmer.bat starts). */
export interface ExternalEngineState {
    configured: boolean;
    reachable: boolean;
    baseUrl?: string | null;
    service?: string | null;
    model?: string | null;
    loaded?: boolean;
    state?: string | null;
    context?: number | null;
}

/** Reads the host's view of the external engine now and then, and exposes a manual refresh after an action. */
export function useExternalEngine(pollMs = 2500) {
    const [external, setExternal] = useState<ExternalEngineState | null>(null), [tick, setTick] = useState(0);
    const refresh = useCallback(() => setTick(v => v + 1), []);
    useEffect(() => {
        let alive = true;
        const read = () => api.get<ExternalEngineState>('/api/external-engine').then(s => { if (alive)
            setExternal(s); }).catch(() => { });
        void read();
        const timer = setInterval(read, pollMs);
        return () => { alive = false; clearInterval(timer); };
    }, [pollMs, tick]);
    return { external, refresh };
}
