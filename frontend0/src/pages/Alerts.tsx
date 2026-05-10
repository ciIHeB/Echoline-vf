import { useState, useEffect, useCallback } from 'react';
import { client } from '../lib/api';
import type { AlertsSummary } from '../lib/api';
import type { Alert, Equipment as EquipmentType } from '../lib/types';
import { getSeverityBg, getEquipmentIcon } from '../lib/types';
import { Search, Bell, BellOff, CheckCircle, EyeOff, Trash2 } from 'lucide-react';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { useIngestionAutoRefresh } from '../lib/useIngestionAutoRefresh';

export default function Alerts() {
    const [alerts, setAlerts] = useState<Alert[]>([]);
    const [equipment, setEquipment] = useState<EquipmentType[]>([]);
    const [summary, setSummary] = useState<AlertsSummary | null>(null);
    const [loading, setLoading] = useState(true);
    const [filterSeverity, setFilterSeverity] = useState('all');
    const [filterType, setFilterType] = useState('all');
    const [showResolved, setShowResolved] = useState(false);
    const [search, setSearch] = useState('');
    const [page, setPage] = useState(1);
    const [hasNextPage, setHasNextPage] = useState(false);
    const pageSize = 8;

    const loadData = useCallback(async () => {
        try {
            const offset = (page - 1) * pageSize;
            const [alertRes, eqRes, summaryRes] = await Promise.all([
                client.entities.alerts.query({
                    query: {
                        severity: filterSeverity,
                        type: filterType,
                        search,
                        show_resolved: showResolved,
                    },
                    sort: '-created_at',
                    limit: pageSize + 1,
                    offset,
                }),
                client.entities.equipment.query({ query: {}, limit: 50 }),
                client.entities.alerts.summary(),
            ]);

            const rawAlerts = alertRes.data?.items || [];
            setHasNextPage(rawAlerts.length > pageSize);
            setAlerts(rawAlerts.slice(0, pageSize));
            setEquipment(eqRes.data?.items || []);
            setSummary(summaryRes.data || null);
        } catch (e) {
            console.error(e);
        } finally {
            setLoading(false);
        }
    }, [filterSeverity, filterType, page, search, showResolved]);

    useEffect(() => {
        void loadData();
    }, [loadData]);

    useIngestionAutoRefresh(loadData, 30000);

    useEffect(() => {
        setPage(1);
    }, [filterSeverity, filterType, search, showResolved]);

    const resolveAlert = async (alertId: number) => {
        const resolvedAt = new Date().toISOString();
        try {
            await client.entities.alerts.update({
                id: String(alertId),
                data: { is_resolved: true, resolved_at: resolvedAt },
            });
            await loadData();
            toast.success('Alerte resolue');
        } catch (e) {
            toast.error('Erreur lors de la resolution');
        }
    };

    const ignoreAlert = async (alertId: number) => {
        try {
            await client.entities.alerts.ignore({ id: String(alertId) });
            await loadData();
            toast.success('Alerte ignoree');
        } catch (e) {
            toast.error("Erreur lors de l'ignorance");
        }
    };

    const deleteAlert = async (alertId: number) => {
        try {
            await client.entities.alerts.delete({ id: String(alertId) });
            await loadData();
            toast.success('Alerte supprimee');
        } catch (e) {
            toast.error('Erreur lors de la suppression');
        }
    };

    const getEquipmentName = (id: number) => {
        const eq = equipment.find((e) => e.id === id);
        return eq ? eq.name : `Equipement #${id}`;
    };

    const getEquipmentType = (id: number) => {
        const eq = equipment.find((e) => e.id === id);
        return eq?.type || '';
    };

    const occurrences = (alert: Alert) => Math.max(1, Number(alert.occurrence_count || 1));
    const criticalCount = summary?.totals?.critical ?? 0;
    const warningCount = summary?.totals?.warning ?? 0;
    const infoCount = summary?.totals?.info ?? 0;

    if (loading) {
        return (
            <div className="flex items-center justify-center h-[80vh]">
                <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500 mx-auto" />
            </div>
        );
    }

    return (
        <div className="space-y-6">
            <div>
                <h1 className="text-2xl font-bold text-white">Alertes & Anomalies</h1>
                <p className="text-gray-400 text-sm mt-1">Detection d'anomalies et gestion des alertes reseau</p>
            </div>

            <div className="grid grid-cols-3 gap-4">
                <div className="bg-red-500/10 border border-red-500/20 rounded-xl p-4 text-center">
                    <p className="text-3xl font-bold text-red-400">{criticalCount}</p>
                    <p className="text-xs text-gray-400 mt-1">Critiques</p>
                </div>
                <div className="bg-amber-500/10 border border-amber-500/20 rounded-xl p-4 text-center">
                    <p className="text-3xl font-bold text-amber-400">{warningCount}</p>
                    <p className="text-xs text-gray-400 mt-1">Avertissements</p>
                </div>
                <div className="bg-blue-500/10 border border-blue-500/20 rounded-xl p-4 text-center">
                    <p className="text-3xl font-bold text-blue-400">{infoCount}</p>
                    <p className="text-xs text-gray-400 mt-1">Informations</p>
                </div>
            </div>

            <div className="flex flex-wrap gap-3 items-center">
                <div className="relative flex-1 min-w-[200px] max-w-sm">
                    <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
                    <Input
                        placeholder="Rechercher dans les alertes..."
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        className="pl-9 bg-[#111827] border-[#374151] text-white placeholder:text-gray-500"
                    />
                </div>
                <select
                    value={filterSeverity}
                    onChange={(e) => setFilterSeverity(e.target.value)}
                    className="bg-[#111827] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm"
                >
                    <option value="all">Toutes severites</option>
                    <option value="critical">Critique</option>
                    <option value="warning">Avertissement</option>
                    <option value="info">Information</option>
                </select>
                <select
                    value={filterType}
                    onChange={(e) => setFilterType(e.target.value)}
                    className="bg-[#111827] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm"
                >
                    <option value="all">Tous types</option>
                    <option value="anomaly">Anomalie</option>
                    <option value="threshold">Seuil</option>
                    <option value="prediction">Prediction</option>
                    <option value="system">Systeme</option>
                </select>
                <Button
                    variant="outline"
                    size="sm"
                    className={`border-[#374151] ${showResolved ? 'text-emerald-400 border-emerald-500/30' : 'text-gray-400'} hover:bg-[#1F2937]`}
                    onClick={() => setShowResolved(!showResolved)}
                >
                    {showResolved ? <BellOff className="w-4 h-4 mr-1" /> : <Bell className="w-4 h-4 mr-1" />}
                    {showResolved ? 'Masquer traitees' : 'Afficher traitees'}
                </Button>
            </div>

            <div className="space-y-3">
                {alerts.length === 0 ? (
                    <div className="bg-[#111827] border border-[#374151] rounded-xl p-12 text-center">
                        <Bell className="w-12 h-12 text-gray-600 mx-auto mb-3" />
                        <p className="text-gray-400">Aucune alerte trouvee</p>
                    </div>
                ) : (
                    alerts.map((alert) => {
                        const isIgnored = Boolean(alert.is_ignored);
                        const isResolved = Boolean(alert.is_resolved);
                        const isTreated = isIgnored || isResolved;

                        return (
                            <div
                                key={alert.id}
                                className={`bg-[#111827] border rounded-xl p-4 transition-all ${
                                    isTreated ? 'border-[#374151] opacity-70' : 'border-[#374151] hover:border-blue-500/30'
                                }`}
                            >
                                <div className="flex items-start justify-between gap-4">
                                    <div className="flex items-start gap-3 flex-1">
                                        <span className={`text-xs px-2.5 py-1 rounded-full border flex-shrink-0 mt-0.5 ${getSeverityBg(alert.severity)}`}>
                                            {alert.severity === 'critical' ? 'CRITIQUE' : alert.severity === 'warning' ? 'ATTENTION' : 'INFO'}
                                        </span>
                                        <div className="flex-1 min-w-0">
                                            <p className="text-white text-sm leading-relaxed">{alert.message}</p>
                                            <div className="flex flex-wrap items-center gap-3 mt-2 text-xs text-gray-500">
                                                <span className="flex items-center gap-1">
                                                    {getEquipmentIcon(getEquipmentType(alert.equipment_id))} {getEquipmentName(alert.equipment_id)}
                                                </span>
                                                {occurrences(alert) > 1 && (
                                                    <span className="bg-blue-500/10 text-blue-300 border border-blue-500/30 px-2 py-0.5 rounded">
                                                        x{occurrences(alert)}
                                                    </span>
                                                )}
                                                <span className="bg-[#1F2937] px-2 py-0.5 rounded text-gray-400">{alert.type}</span>
                                                {alert.metric_value > 0 && (
                                                    <span>
                                                        Valeur: <strong className="text-gray-300">{alert.metric_value}</strong> (seuil: {alert.threshold_value})
                                                    </span>
                                                )}
                                                <span>{new Date(alert.created_at).toLocaleString('fr-FR')}</span>
                                            </div>
                                        </div>
                                    </div>

                                    <div className="flex items-center gap-2 flex-shrink-0">
                                        {!isTreated && (
                                            <>
                                                <Button
                                                    variant="outline"
                                                    size="sm"
                                                    className="border-amber-500/30 text-amber-300 hover:bg-amber-500/10"
                                                    onClick={() => ignoreAlert(alert.id)}
                                                >
                                                    <EyeOff className="w-4 h-4 mr-1" /> Ignore
                                                </Button>
                                                <Button
                                                    variant="outline"
                                                    size="sm"
                                                    className="border-emerald-500/30 text-emerald-400 hover:bg-emerald-500/10"
                                                    onClick={() => resolveAlert(alert.id)}
                                                >
                                                    <CheckCircle className="w-4 h-4 mr-1" /> Resoudre
                                                </Button>
                                            </>
                                        )}

                                        <Button
                                            variant="outline"
                                            size="sm"
                                            className="border-red-500/30 text-red-300 hover:bg-red-500/10"
                                            onClick={() => deleteAlert(alert.id)}
                                        >
                                            <Trash2 className="w-4 h-4 mr-1" /> Delete
                                        </Button>

                                        {isResolved && (
                                            <span className="text-xs text-emerald-400 flex items-center gap-1">
                                                <CheckCircle className="w-4 h-4" /> Resolu
                                            </span>
                                        )}
                                        {isIgnored && (
                                            <span className="text-xs text-amber-300 flex items-center gap-1">
                                                <BellOff className="w-4 h-4" /> Ignore
                                            </span>
                                        )}
                                    </div>
                                </div>
                            </div>
                        );
                    })
                )}
            </div>

            <div className="flex items-center justify-between pt-2">
                <p className="text-xs text-gray-500">
                    Page {page} - {summary?.totals?.alerts ?? 0} alertes dedupees
                </p>
                <div className="flex items-center gap-2">
                    <Button
                        variant="outline"
                        size="sm"
                        className="border-[#374151] text-gray-300 hover:bg-[#1F2937]"
                        onClick={() => setPage((prev) => Math.max(1, prev - 1))}
                        disabled={page <= 1}
                    >
                        Previous
                    </Button>
                    <Button
                        variant="outline"
                        size="sm"
                        className="border-[#374151] text-gray-300 hover:bg-[#1F2937]"
                        onClick={() => setPage((prev) => prev + 1)}
                        disabled={!hasNextPage}
                    >
                        Next
                    </Button>
                </div>
            </div>
        </div>
    );
}
