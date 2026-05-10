import { useCallback, useEffect, useMemo, useState } from 'react';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { CheckCircle, RefreshCw, Server, Settings as SettingsIcon, Trash2, XCircle } from 'lucide-react';
import { client } from '../lib/api';
import { getAPIBaseURL } from '../lib/config';

const REFRESH_INTERVAL_KEY = 'echo_line_ui_refresh_sec';
const SHOW_ADVANCED_KEY = 'echo_line_ui_show_advanced';

const LOCAL_KEYS_TO_CLEAR = [
    'echo-line-local-user',
    'echo_line_official_resolved_alert_ids',
    'echo_line_official_recommendation_status',
    'echo_line_official_local_connections',
    'echo_line_official_connection_overrides',
    'echo_line_official_hidden_connection_ids',
    'topology_positions',
];

type BackendStatus = {
    ok: boolean;
    message: string;
    checkedAt: string;
};

function summarizeBackendResponse(response: unknown): string {
    if (!response) return 'No payload';
    if (typeof response === 'string') return response;
    if (typeof response !== 'object') return String(response);

    const row = response as Record<string, unknown>;
    if (typeof row.status === 'string') return row.status;
    if (typeof row.message === 'string') return row.message;
    return JSON.stringify(row).slice(0, 120);
}

export default function Settings() {
    const [refreshIntervalSec, setRefreshIntervalSec] = useState(30);
    const [showAdvanced, setShowAdvanced] = useState(false);
    const [backendStatus, setBackendStatus] = useState<BackendStatus | null>(null);
    const [checkingBackend, setCheckingBackend] = useState(false);
    const [runningIngestion, setRunningIngestion] = useState(false);
    const [clearingCache, setClearingCache] = useState(false);

    useEffect(() => {
        const refreshRaw = window.localStorage.getItem(REFRESH_INTERVAL_KEY);
        const advancedRaw = window.localStorage.getItem(SHOW_ADVANCED_KEY);

        const refreshValue = Number(refreshRaw);
        if (Number.isFinite(refreshValue) && refreshValue >= 5 && refreshValue <= 300) {
            setRefreshIntervalSec(refreshValue);
        }

        if (advancedRaw === 'true') {
            setShowAdvanced(true);
        }
    }, []);

    useEffect(() => {
        window.localStorage.setItem(REFRESH_INTERVAL_KEY, String(refreshIntervalSec));
    }, [refreshIntervalSec]);

    useEffect(() => {
        window.localStorage.setItem(SHOW_ADVANCED_KEY, String(showAdvanced));
    }, [showAdvanced]);

    const checkBackend = useCallback(async () => {
        setCheckingBackend(true);
        try {
            const response = await client.system.getIngestionStatus();
            const message = summarizeBackendResponse(response);
            setBackendStatus({
                ok: true,
                message,
                checkedAt: new Date().toISOString(),
            });
            toast.success('Backend joignable');
        } catch (error) {
            const message = error instanceof Error ? error.message : 'Backend unreachable';
            setBackendStatus({
                ok: false,
                message,
                checkedAt: new Date().toISOString(),
            });
            toast.error('Backend non joignable');
        } finally {
            setCheckingBackend(false);
        }
    }, []);

    const runIngestionNow = useCallback(async () => {
        setRunningIngestion(true);
        try {
            const response = await client.system.runIngestionNow();
            toast.success(response.message || 'Ingestion lancee');
        } catch (error) {
            const message = error instanceof Error ? error.message : 'Erreur ingestion';
            toast.error(message);
        } finally {
            setRunningIngestion(false);
        }
    }, []);

    const clearLocalCache = useCallback(() => {
        setClearingCache(true);
        try {
            LOCAL_KEYS_TO_CLEAR.forEach((key) => window.localStorage.removeItem(key));
            toast.success('Cache local nettoye');
        } catch (error) {
            console.error('Failed to clear cache', error);
            toast.error('Nettoyage local echoue');
        } finally {
            setClearingCache(false);
        }
    }, []);

    const backendLabel = useMemo(() => {
        if (!backendStatus) return 'Not checked yet';
        return `${backendStatus.message} (${new Date(backendStatus.checkedAt).toLocaleString('fr-FR')})`;
    }, [backendStatus]);

    return (
        <div className="space-y-6">
            <div>
                <h1 className="text-2xl font-bold text-white">Parametres</h1>
                <p className="text-gray-400 text-sm mt-1">
                    Configuration runtime, diagnostics backend et maintenance locale.
                </p>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="bg-[#111827] border border-[#374151] rounded-xl p-5 space-y-4">
                    <div className="flex items-center gap-2">
                        <Server className="w-5 h-5 text-blue-400" />
                        <h2 className="text-white font-semibold">Backend</h2>
                    </div>
                    <div className="bg-[#1F2937] rounded-lg p-3 border border-[#374151]">
                        <p className="text-xs text-gray-500 uppercase tracking-wider">API base URL</p>
                        <p className="text-sm text-cyan-300 mt-1">{getAPIBaseURL()}</p>
                    </div>
                    <div className="bg-[#1F2937] rounded-lg p-3 border border-[#374151]">
                        <p className="text-xs text-gray-500 uppercase tracking-wider">Etat backend</p>
                        <div className="flex items-center gap-2 mt-2">
                            {backendStatus?.ok ? (
                                <CheckCircle className="w-4 h-4 text-emerald-400" />
                            ) : (
                                <XCircle className="w-4 h-4 text-amber-400" />
                            )}
                            <p className="text-sm text-gray-200">{backendLabel}</p>
                        </div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                        <Button
                            variant="outline"
                            onClick={() => void checkBackend()}
                            disabled={checkingBackend}
                            className="border-[#374151] text-gray-300 hover:bg-[#1F2937]"
                        >
                            <RefreshCw className={`w-4 h-4 mr-2 ${checkingBackend ? 'animate-spin' : ''}`} />
                            {checkingBackend ? 'Checking...' : 'Verifier connexion'}
                        </Button>
                        <Button
                            onClick={() => void runIngestionNow()}
                            disabled={runningIngestion}
                            className="bg-blue-600 hover:bg-blue-700 text-white"
                        >
                            <RefreshCw className={`w-4 h-4 mr-2 ${runningIngestion ? 'animate-spin' : ''}`} />
                            {runningIngestion ? 'Ingestion...' : 'Lancer ingestion'}
                        </Button>
                    </div>
                </div>

                <div className="bg-[#111827] border border-[#374151] rounded-xl p-5 space-y-4">
                    <div className="flex items-center gap-2">
                        <SettingsIcon className="w-5 h-5 text-indigo-400" />
                        <h2 className="text-white font-semibold">UI Preferences</h2>
                    </div>
                    <div>
                        <label className="text-gray-400 text-xs block mb-2">Auto refresh interval (seconds)</label>
                        <input
                            type="number"
                            min={5}
                            max={300}
                            value={refreshIntervalSec}
                            onChange={(event) => {
                                const next = Number(event.target.value);
                                if (!Number.isFinite(next)) return;
                                setRefreshIntervalSec(Math.max(5, Math.min(300, Math.round(next))));
                            }}
                            className="w-full bg-[#1F2937] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm"
                        />
                        <p className="text-xs text-gray-500 mt-2">
                            Sauvegarde locale. Utilise ce delai pour harmoniser les pages dashboard/reports.
                        </p>
                    </div>
                    <label className="flex items-center gap-3 cursor-pointer select-none">
                        <input
                            type="checkbox"
                            checked={showAdvanced}
                            onChange={(event) => setShowAdvanced(event.target.checked)}
                            className="w-4 h-4 rounded bg-[#1F2937] border-[#374151]"
                        />
                        <span className="text-sm text-gray-300">Afficher les informations avancees</span>
                    </label>
                    {showAdvanced && (
                        <div className="bg-[#1F2937] border border-[#374151] rounded-lg p-3">
                            <p className="text-xs text-gray-500 uppercase tracking-wider">Diagnostics</p>
                            <p className="text-sm text-gray-300 mt-1">
                                Local storage keys tracked: {LOCAL_KEYS_TO_CLEAR.length}
                            </p>
                            <p className="text-sm text-gray-300 mt-1">
                                Browser timezone: {Intl.DateTimeFormat().resolvedOptions().timeZone}
                            </p>
                        </div>
                    )}
                </div>
            </div>

            <div className="bg-[#111827] border border-[#374151] rounded-xl p-5">
                <div className="flex items-center gap-2 mb-4">
                    <Trash2 className="w-5 h-5 text-red-400" />
                    <h2 className="text-white font-semibold">Maintenance locale</h2>
                </div>
                <p className="text-sm text-gray-400 mb-4">
                    Efface le cache local de l&apos;application (alertes resolvees, overrides topologie, preferences).
                </p>
                <Button
                    variant="outline"
                    onClick={clearLocalCache}
                    disabled={clearingCache}
                    className="border-red-500/40 text-red-300 hover:bg-red-500/10"
                >
                    <Trash2 className={`w-4 h-4 mr-2 ${clearingCache ? 'animate-pulse' : ''}`} />
                    {clearingCache ? 'Nettoyage...' : 'Vider cache local'}
                </Button>
            </div>
        </div>
    );
}
