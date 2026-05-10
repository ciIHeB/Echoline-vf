import { useCallback, useEffect, useMemo, useState } from 'react';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { AlertTriangle, Activity, FileDown, Server, Wrench } from 'lucide-react';
import { client } from '../lib/api';
import { getSeverityBg, getStatusBg } from '../lib/types';
import type { Alert, Equipment, MaintenanceRecommendation, MetricHistory } from '../lib/types';
import { useIngestionAutoRefresh } from '../lib/useIngestionAutoRefresh';

type ReportPayload = {
    generated_at: string;
    summary: {
        equipment_total: number;
        active_alerts: number;
        pending_maintenance: number;
        metric_points: number;
    };
    status_breakdown: Record<string, number>;
    critical_alerts: Array<{
        id: number;
        equipment_id: number;
        severity: string;
        message: string;
        created_at: string;
    }>;
    pending_recommendations: Array<{
        id: number;
        equipment_id: number;
        priority: string;
        action_type: string;
        status: string;
        created_at: string;
    }>;
};

function formatDate(value: string) {
    return new Date(value).toLocaleString('fr-FR');
}

export default function Reports() {
    const [equipment, setEquipment] = useState<Equipment[]>([]);
    const [alerts, setAlerts] = useState<Alert[]>([]);
    const [recommendations, setRecommendations] = useState<MaintenanceRecommendation[]>([]);
    const [metrics, setMetrics] = useState<MetricHistory[]>([]);
    const [loading, setLoading] = useState(true);
    const [downloading, setDownloading] = useState(false);

    const loadData = useCallback(async () => {
        try {
            const [eqRes, alertRes, recRes, metricRes] = await Promise.all([
                client.entities.equipment.query({ query: {}, limit: 500 }),
                client.entities.alerts.query({ query: {}, sort: '-created_at', limit: 500 }),
                client.entities.maintenance_recommendations.query({ query: {}, sort: '-created_at', limit: 500 }),
                client.entities.metric_history.query({ query: {}, sort: '-recorded_at', limit: 3000 }),
            ]);
            setEquipment(eqRes.data?.items || []);
            setAlerts(alertRes.data?.items || []);
            setRecommendations(recRes.data?.items || []);
            setMetrics(metricRes.data?.items || []);
        } catch (error) {
            console.error('Failed to load reports data', error);
            toast.error('Impossible de charger les donnees des rapports');
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        void loadData();
    }, [loadData]);

    useIngestionAutoRefresh(loadData, 60000);

    const activeAlerts = useMemo(
        () => alerts.filter((alert) => !alert.is_resolved),
        [alerts],
    );
    const criticalAlerts = useMemo(
        () => activeAlerts.filter((alert) => alert.severity === 'critical'),
        [activeAlerts],
    );
    const pendingMaintenance = useMemo(
        () => recommendations.filter((recommendation) => recommendation.status === 'pending'),
        [recommendations],
    );

    const statusBreakdown = useMemo(() => {
        const breakdown: Record<string, number> = {
            online: 0,
            warning: 0,
            critical: 0,
            offline: 0,
        };
        equipment.forEach((item) => {
            breakdown[item.status] = (breakdown[item.status] || 0) + 1;
        });
        return breakdown;
    }, [equipment]);

    const latestMetricAt = useMemo(() => {
        if (metrics.length === 0) return null;
        return metrics.reduce((latest, row) => {
            if (!latest) return row.recorded_at;
            return new Date(row.recorded_at).getTime() > new Date(latest).getTime()
                ? row.recorded_at
                : latest;
        }, '' as string);
    }, [metrics]);

    const buildReport = useCallback((): ReportPayload => {
        return {
            generated_at: new Date().toISOString(),
            summary: {
                equipment_total: equipment.length,
                active_alerts: activeAlerts.length,
                pending_maintenance: pendingMaintenance.length,
                metric_points: metrics.length,
            },
            status_breakdown: statusBreakdown,
            critical_alerts: criticalAlerts.slice(0, 50).map((alert) => ({
                id: alert.id,
                equipment_id: alert.equipment_id,
                severity: alert.severity,
                message: alert.message,
                created_at: alert.created_at,
            })),
            pending_recommendations: pendingMaintenance.slice(0, 50).map((recommendation) => ({
                id: recommendation.id,
                equipment_id: recommendation.equipment_id,
                priority: recommendation.priority,
                action_type: recommendation.action_type,
                status: recommendation.status,
                created_at: recommendation.created_at,
            })),
        };
    }, [activeAlerts.length, criticalAlerts, equipment.length, metrics.length, pendingMaintenance, statusBreakdown]);

    const downloadJsonReport = useCallback(() => {
        try {
            setDownloading(true);
            const report = buildReport();
            const content = JSON.stringify(report, null, 2);
            const blob = new Blob([content], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const now = new Date();
            const stamp = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(now.getDate()).padStart(2, '0')}_${String(now.getHours()).padStart(2, '0')}${String(now.getMinutes()).padStart(2, '0')}`;
            const link = document.createElement('a');
            link.href = url;
            link.download = `echoline_report_${stamp}.json`;
            link.click();
            URL.revokeObjectURL(url);
            toast.success('Rapport JSON genere');
        } catch (error) {
            console.error('Failed to generate report', error);
            toast.error('Generation du rapport echouee');
        } finally {
            setDownloading(false);
        }
    }, [buildReport]);

    if (loading) {
        return (
            <div className="flex items-center justify-center h-[80vh]">
                <div className="text-center">
                    <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500 mx-auto mb-4" />
                    <p className="text-gray-400">Chargement des rapports...</p>
                </div>
            </div>
        );
    }

    return (
        <div className="space-y-6">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
                <div>
                    <h1 className="text-2xl font-bold text-white">Rapports & Exports</h1>
                    <p className="text-gray-400 text-sm mt-1">
                        Vue consolidee des donnees monitoring et export operationnel.
                    </p>
                </div>
                <Button
                    onClick={downloadJsonReport}
                    disabled={downloading}
                    className="bg-blue-600 hover:bg-blue-700 text-white"
                >
                    <FileDown className={`w-4 h-4 mr-2 ${downloading ? 'animate-pulse' : ''}`} />
                    {downloading ? 'Generation...' : 'Exporter JSON'}
                </Button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="bg-[#111827] border border-[#374151] rounded-xl p-4">
                    <p className="text-gray-400 text-xs uppercase tracking-wider">Equipements</p>
                    <p className="text-3xl text-white font-bold mt-2">{equipment.length}</p>
                    <p className="text-xs text-gray-500 mt-1">Parc total monitore</p>
                </div>
                <div className="bg-[#111827] border border-[#374151] rounded-xl p-4">
                    <p className="text-gray-400 text-xs uppercase tracking-wider">Alertes actives</p>
                    <p className="text-3xl text-amber-400 font-bold mt-2">{activeAlerts.length}</p>
                    <p className="text-xs text-gray-500 mt-1">{criticalAlerts.length} critiques</p>
                </div>
                <div className="bg-[#111827] border border-[#374151] rounded-xl p-4">
                    <p className="text-gray-400 text-xs uppercase tracking-wider">Maintenance</p>
                    <p className="text-3xl text-indigo-400 font-bold mt-2">{pendingMaintenance.length}</p>
                    <p className="text-xs text-gray-500 mt-1">Actions en attente</p>
                </div>
                <div className="bg-[#111827] border border-[#374151] rounded-xl p-4">
                    <p className="text-gray-400 text-xs uppercase tracking-wider">Points metriques</p>
                    <p className="text-3xl text-cyan-400 font-bold mt-2">{metrics.length}</p>
                    <p className="text-xs text-gray-500 mt-1">
                        Derniere collecte: {latestMetricAt ? formatDate(latestMetricAt) : 'N/A'}
                    </p>
                </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="bg-[#111827] border border-[#374151] rounded-xl p-5">
                    <div className="flex items-center gap-2 mb-4">
                        <Server className="w-5 h-5 text-blue-400" />
                        <h2 className="text-white font-semibold">Repartition des statuts</h2>
                    </div>
                    <div className="space-y-3">
                        {Object.entries(statusBreakdown).map(([status, count]) => (
                            <div key={status} className="flex items-center justify-between bg-[#1F2937] rounded-lg px-3 py-2">
                                <span className={`text-xs px-2 py-0.5 rounded-full border ${getStatusBg(status)}`}>
                                    {status}
                                </span>
                                <span className="text-white font-semibold">{count}</span>
                            </div>
                        ))}
                    </div>
                </div>

                <div className="bg-[#111827] border border-[#374151] rounded-xl p-5">
                    <div className="flex items-center gap-2 mb-4">
                        <AlertTriangle className="w-5 h-5 text-amber-400" />
                        <h2 className="text-white font-semibold">Alertes critiques recentes</h2>
                    </div>
                    <div className="space-y-2 max-h-[280px] overflow-y-auto pr-1">
                        {criticalAlerts.slice(0, 8).map((alert) => (
                            <div key={alert.id} className="bg-[#1F2937] rounded-lg px-3 py-2">
                                <div className="flex items-start gap-2">
                                    <span className={`text-xs px-2 py-0.5 rounded-full border mt-0.5 ${getSeverityBg(alert.severity)}`}>
                                        {alert.severity}
                                    </span>
                                    <div className="min-w-0">
                                        <p className="text-white text-sm">{alert.message}</p>
                                        <p className="text-gray-500 text-xs mt-1">
                                            Equipement #{alert.equipment_id} - {formatDate(alert.created_at)}
                                        </p>
                                    </div>
                                </div>
                            </div>
                        ))}
                        {criticalAlerts.length === 0 && (
                            <p className="text-gray-500 text-sm">Aucune alerte critique active.</p>
                        )}
                    </div>
                </div>
            </div>

            <div className="bg-[#111827] border border-[#374151] rounded-xl p-5">
                <div className="flex items-center gap-2 mb-4">
                    <Wrench className="w-5 h-5 text-indigo-400" />
                    <h2 className="text-white font-semibold">Backlog maintenance (pending)</h2>
                </div>
                <div className="space-y-2">
                    {pendingMaintenance.slice(0, 8).map((recommendation) => (
                        <div key={recommendation.id} className="bg-[#1F2937] rounded-lg px-3 py-2 flex items-center justify-between gap-3">
                            <div>
                                <p className="text-white text-sm">
                                    #{recommendation.id} - Equipement #{recommendation.equipment_id}
                                </p>
                                <p className="text-xs text-gray-500 mt-1">
                                    {recommendation.action_type} - {recommendation.estimated_downtime}
                                </p>
                            </div>
                            <span className="text-xs text-amber-400 border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 rounded-full">
                                {recommendation.priority}
                            </span>
                        </div>
                    ))}
                    {pendingMaintenance.length === 0 && (
                        <p className="text-gray-500 text-sm">Aucune recommandation en attente.</p>
                    )}
                </div>
            </div>

            <div className="bg-[#111827] border border-[#374151] rounded-xl p-5 flex items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                    <Activity className="w-5 h-5 text-cyan-400" />
                    <div>
                        <p className="text-white text-sm font-medium">Source de donnees vivante</p>
                        <p className="text-gray-500 text-xs">
                            Rafraichissement automatique active (60s) depuis l&apos;API monitoring.
                        </p>
                    </div>
                </div>
                <Button variant="outline" className="border-[#374151] text-gray-300 hover:bg-[#1F2937]" onClick={() => void loadData()}>
                    Recharger
                </Button>
            </div>
        </div>
    );
}
