import { Fragment, useState, useEffect, useCallback, useMemo } from 'react';
import { client, type AIHostPredictionResult } from '../lib/api';
import { useNavigate, useLocation } from 'react-router-dom';
import type { Equipment, Alert, MaintenanceRecommendation } from '../lib/types';
import { getStatusBg, getSeverityBg, getEquipmentIcon, getEquipmentTypeLabel } from '../lib/types';
import {
    AlertTriangle, CheckCircle, XCircle, Server, Shield, Wifi, Router,
    BarChart3, Network, Wrench, ClipboardList, History, LogOut, Menu, X, ChevronRight, Brain, RefreshCw, FileText, Settings, Search
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { AreaChart, Area, ResponsiveContainer } from 'recharts';
import { toast } from 'sonner';
import { useIngestionAutoRefresh } from '../lib/useIngestionAutoRefresh';

const HERO_IMAGE = 'https://mgx-backend-cdn.metadl.com/generate/images/554388/2026-03-20/ce4f450e-a8bf-4146-82d5-7fa933764393.png';

const navItems = [
    { path: '/dashboard', label: 'Dashboard', icon: BarChart3 },
    { path: '/topology', label: 'Topologie', icon: Network },
    { path: '/equipment', label: 'Equipements', icon: Server },
    { path: '/alerts', label: 'Alertes', icon: AlertTriangle },
    { path: '/maintenance', label: 'Maintenance', icon: Wrench },
    { path: '/metrics', label: 'Historique', icon: History },
    { path: '/reports', label: 'Rapports', icon: FileText },
    { path: '/settings', label: 'Parametres', icon: Settings },
];

export function Sidebar({
    onLogout,
    onRunIngestion,
    ingestionRunning,
}: {
    onLogout: () => void;
    onRunIngestion: () => void;
    ingestionRunning: boolean;
}) {
    const navigate = useNavigate();
    const location = useLocation();
    const [collapsed, setCollapsed] = useState(false);

    return (
        <aside className={`fixed left-0 top-0 h-full bg-[#111827] border-r border-[#374151] z-40 transition-all duration-300 ${collapsed ? 'w-16' : 'w-60'}`}>
            {/* Logo */}
            <div className="h-16 flex items-center justify-between px-4 border-b border-[#374151]">
                {!collapsed && (
                    <div className="flex items-center gap-2">
                        <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center">
                            <Brain className="w-5 h-5 text-white" />
                        </div>
                        <span className="text-white font-bold text-lg">ECHO-LINE</span>
                    </div>
                )}
                <button onClick={() => setCollapsed(!collapsed)} className="text-gray-400 hover:text-white p-1">
                    {collapsed ? <Menu className="w-5 h-5" /> : <X className="w-5 h-5" />}
                </button>
            </div>

            {/* Nav */}
            <nav className="p-2 space-y-1 mt-2">
                {navItems.map((item) => {
                    const isActive = location.pathname === item.path;
                    return (
                        <button
                            key={item.path}
                            onClick={() => navigate(item.path)}
                            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all ${isActive
                                ? 'bg-blue-600/20 text-blue-400 border border-blue-500/30'
                                : 'text-gray-400 hover:text-white hover:bg-[#1F2937]'
                                }`}
                        >
                            <item.icon className="w-5 h-5 flex-shrink-0" />
                            {!collapsed && <span>{item.label}</span>}
                        </button>
                    );
                })}
            </nav>

            {/* Force ingestion */}
            <div className="px-2 mt-1">
                <button
                    onClick={onRunIngestion}
                    disabled={ingestionRunning}
                    className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-all border ${
                        ingestionRunning
                            ? 'bg-[#1F2937] text-gray-500 border-[#374151] cursor-not-allowed'
                            : 'text-cyan-300 border-cyan-500/30 hover:bg-cyan-500/10'
                    }`}
                >
                    <RefreshCw className={`w-5 h-5 flex-shrink-0 ${ingestionRunning ? 'animate-spin' : ''}`} />
                    {!collapsed && <span>{ingestionRunning ? 'Ingestion...' : 'Force Ingestion'}</span>}
                </button>
            </div>

            {/* Logout */}
            <div className="absolute bottom-4 left-0 right-0 px-2">
                <button
                    onClick={onLogout}
                    className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm text-gray-400 hover:text-red-400 hover:bg-red-500/10 transition-all"
                >
                    <LogOut className="w-5 h-5 flex-shrink-0" />
                    {!collapsed && <span>Deconnexion</span>}
                </button>
            </div>
        </aside>
    );
}

export function DashboardLayout({ children, onLogout }: { children: React.ReactNode; onLogout: () => void }) {
    const [ingestionRunning, setIngestionRunning] = useState(false);

    const handleRunIngestion = useCallback(async () => {
        if (ingestionRunning) return;
        setIngestionRunning(true);
        try {
            const response = await client.system.runIngestionNow();
            toast.success(response.message || 'Ingestion forsee terminee');
        } catch (error) {
            const message = error instanceof Error ? error.message : 'Erreur pendant ingestion forsee';
            toast.error(message);
        } finally {
            setIngestionRunning(false);
        }
    }, [ingestionRunning]);

    return (
        <div className="min-h-screen bg-[#0B1120]">
            <Sidebar
                onLogout={onLogout}
                onRunIngestion={handleRunIngestion}
                ingestionRunning={ingestionRunning}
            />
            <main className="ml-60 p-6">{children}</main>
        </div>
    );
}

// Mini chart data for sparklines
const generateSparkData = () => {
    return Array.from({ length: 12 }, (_, i) => ({
        t: i,
        v: 40 + Math.random() * 40,
    }));
};

type AIDisplayStatus = 'normal' | 'risk_before_problem' | 'problem' | 'unknown';
type AITableFilter = 'all' | AIDisplayStatus;

function normalizeAIDisplayStatus(status: string | null | undefined): AIDisplayStatus {
    const value = String(status || '').toLowerCase();
    if (value === 'normal' || value === 'risk_before_problem' || value === 'problem') {
        return value;
    }
    return 'unknown';
}

function aiStatusPriority(status: AIDisplayStatus): number {
    switch (status) {
        case 'problem':
            return 0;
        case 'risk_before_problem':
            return 1;
        case 'normal':
            return 2;
        default:
            return 3;
    }
}

function getAIStatusBadge(status: AIDisplayStatus) {
    switch (status) {
        case 'normal':
            return 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30';
        case 'risk_before_problem':
            return 'bg-amber-500/20 text-amber-300 border-amber-500/30';
        case 'problem':
            return 'bg-red-500/20 text-red-300 border-red-500/30';
        default:
            return 'bg-gray-500/20 text-gray-300 border-gray-500/30';
    }
}

function confidenceToPercentValue(confidence: number | null | undefined): number | null {
    const numeric = Number(confidence);
    if (!Number.isFinite(numeric)) return null;
    const percent = numeric <= 1 ? numeric * 100 : numeric;
    return Math.max(0, Math.min(100, percent));
}

function formatAIConfidence(confidence: number | null | undefined) {
    const percent = confidenceToPercentValue(confidence);
    if (percent === null) return '--';
    return `${Math.round(percent)}%`;
}

export default function Dashboard() {
    const [equipment, setEquipment] = useState<Equipment[]>([]);
    const [alerts, setAlerts] = useState<Alert[]>([]);
    const [recommendations, setRecommendations] = useState<MaintenanceRecommendation[]>([]);
    const [aiPredictions, setAiPredictions] = useState<AIHostPredictionResult[]>([]);
    const [aiLoading, setAiLoading] = useState(true);
    const [aiError, setAiError] = useState<string | null>(null);
    const [aiLastUpdated, setAiLastUpdated] = useState<string | null>(null);
    const [expandedAIDetailRow, setExpandedAIDetailRow] = useState<string | null>(null);
    const [aiSearch, setAiSearch] = useState('');
    const [aiFilter, setAiFilter] = useState<AITableFilter>('all');
    const [loading, setLoading] = useState(true);
    const navigate = useNavigate();

    const loadData = useCallback(async () => {
        try {
            const [eqRes, alertRes, recRes] = await Promise.all([
                client.entities.equipment.query({ query: {}, limit: 50 }),
                client.entities.alerts.query({ query: {}, sort: '-created_at', limit: 50 }),
                client.entities.maintenance_recommendations.query({ query: {}, limit: 50 }),
            ]);
            setEquipment(eqRes.data?.items || []);
            setAlerts(alertRes.data?.items || []);
            setRecommendations(recRes.data?.items || []);
        } catch (e) {
            console.error('Failed to load data', e);
        } finally {
            setLoading(false);
        }
    }, []);

    const loadAIPredictions = useCallback(async () => {
        try {
            const response = await client.ai.getPredictions();
            setAiPredictions(Array.isArray(response.results) ? response.results : []);
            setAiError(null);
            setAiLastUpdated(new Date().toISOString());
        } catch (error) {
            console.error('Failed to load AI predictions', error);
            setAiError(error instanceof Error ? error.message : 'AI backend unreachable');
        } finally {
            setAiLoading(false);
        }
    }, []);

    useEffect(() => {
        void loadData();
    }, [loadData]);

    useEffect(() => {
        void loadAIPredictions();
    }, [loadAIPredictions]);

    const refreshDashboard = useCallback(async () => {
        await Promise.all([loadData(), loadAIPredictions()]);
    }, [loadData, loadAIPredictions]);

    useIngestionAutoRefresh(refreshDashboard, 30000);

    const totalEquipment = equipment.length;
    const onlineCount = equipment.filter(e => e.status === 'online').length;
    const reachableCount = equipment.filter(e => e.status !== 'offline').length;
    const warningCount = equipment.filter(e => e.status === 'warning').length;
    const criticalCount = equipment.filter(e => e.status === 'critical').length;
    const offlineCount = equipment.filter(e => e.status === 'offline').length;
    const criticalOrOfflineCount = criticalCount + offlineCount;
    const activeAlerts = alerts.filter(a => !a.is_resolved).length;
    const criticalAlerts = alerts.filter(a => a.severity === 'critical' && !a.is_resolved).length;
    const pendingMaint = recommendations.filter(r => r.status === 'pending').length;

    const kpis = useMemo(() => [
        { label: 'Equipements', value: totalEquipment, sub: `${reachableCount} joignables`, icon: Server, color: 'blue', sparkData: generateSparkData() },
        { label: 'En ligne', value: reachableCount, sub: `${offlineCount} hors ligne`, icon: CheckCircle, color: 'emerald', sparkData: generateSparkData() },
        { label: 'Alertes Actives', value: activeAlerts, sub: `${criticalAlerts} critiques`, icon: AlertTriangle, color: criticalAlerts > 0 ? 'red' : 'amber', sparkData: generateSparkData() },
        { label: 'Maintenance', value: pendingMaint, sub: 'en attente de validation', icon: Wrench, color: 'indigo', sparkData: generateSparkData() },
    ], [
        totalEquipment,
        reachableCount,
        offlineCount,
        activeAlerts,
        criticalAlerts,
        pendingMaint,
    ]);

    const aiRows = useMemo(() => (
        aiPredictions.map((row, index) => {
            const hostName = row.host?.host || `Host #${row.host?.id ?? index + 1}`;
            const hostRole = row.host?.role || '-';
            const decision = row.final_decision;
            const rawStatus = normalizeAIDisplayStatus(decision?.status);
            const faultScope = String(decision?.fault?.fault_scope || '').toLowerCase();
            const status: AIDisplayStatus = (
                rawStatus === 'problem' && faultScope === 'interface'
                    ? 'risk_before_problem'
                    : rawStatus
            );
            const rowError = typeof row.error === 'string'
                ? row.error
                : row.error?.message || null;
            const predictionResult = row.prediction_result && typeof row.prediction_result === 'object'
                ? row.prediction_result
                : null;
            const openProblems = Array.isArray(row.open_problems)
                ? row.open_problems.filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
                : [];
            const relatedOpenProblems = Array.isArray(decision?.related_open_problems)
                ? decision.related_open_problems.filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
                : [];
            const openProblemsCount = Number.isFinite(Number(row.open_problems_count))
                ? Number(row.open_problems_count)
                : openProblems.length;
            const relatedOpenProblemsCount = Number.isFinite(Number(decision?.related_open_problems_count))
                ? Number(decision?.related_open_problems_count)
                : relatedOpenProblems.length;
            const modelPredictionStatus = normalizeAIDisplayStatus(
                typeof predictionResult?.prediction === 'string'
                    ? predictionResult.prediction
                    : null
            );
            const mainIssue = decision?.fault?.fault_name || (rowError ? 'Prediction failed' : '-');
            const recommendedAction = decision?.fault?.maintenance || '-';
            const confidencePercent = confidenceToPercentValue(decision?.confidence);
            const isRuleOverride =
                modelPredictionStatus !== 'unknown'
                && modelPredictionStatus !== status
                && (decision?.source === 'zabbix_rule' || decision?.source === 'hybrid_rule');

            return {
                key: `${row.host?.id ?? 'ai'}-${index}`,
                hostName,
                hostRole,
                decision,
                faultScope,
                status,
                modelPredictionStatus,
                isRuleOverride,
                rowError,
                mainIssue,
                recommendedAction,
                predictionResult,
                confidencePercent,
                nearestProblem: row.nearest_problem,
                openProblemsCount,
                openProblems,
                relatedOpenProblemsCount,
                relatedOpenProblems,
            };
        }).sort((a, b) => {
            const statusDiff = aiStatusPriority(a.status) - aiStatusPriority(b.status);
            if (statusDiff !== 0) return statusDiff;
            return (b.confidencePercent ?? -1) - (a.confidencePercent ?? -1);
        })
    ), [aiPredictions]);

    const filteredAiRows = useMemo(() => {
        const search = aiSearch.trim().toLowerCase();
        return aiRows.filter((row) => {
            if (aiFilter !== 'all' && row.status !== aiFilter) return false;
            if (!search) return true;
            return (
                row.hostName.toLowerCase().includes(search)
                || row.hostRole.toLowerCase().includes(search)
                || row.mainIssue.toLowerCase().includes(search)
                || row.recommendedAction.toLowerCase().includes(search)
            );
        });
    }, [aiRows, aiFilter, aiSearch]);

    const normalHostsCount = aiRows.filter((row) => row.status === 'normal').length;
    const riskHostsCount = aiRows.filter((row) => row.status === 'risk_before_problem').length;
    const problemHostsCount = aiRows.filter((row) => row.status === 'problem').length;
    const mostCriticalHost = aiRows
        .filter((row) => row.status === 'problem')
        .sort((a, b) => (b.confidencePercent ?? -1) - (a.confidencePercent ?? -1))[0] || null;

    if (loading) {
        return (
            <div className="flex items-center justify-center h-[80vh]">
                <div className="text-center">
                    <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500 mx-auto mb-4" />
                    <p className="text-gray-400">Chargement du dashboard...</p>
                </div>
            </div>
        );
    }

    return (
        <div className="space-y-6">
            {/* Header */}
            <div className="relative rounded-2xl overflow-hidden h-40">
                <img src={HERO_IMAGE} alt="" className="absolute inset-0 w-full h-full object-cover" />
                <div className="absolute inset-0 bg-gradient-to-r from-[#0B1120]/90 to-[#0B1120]/60" />
                <div className="relative z-10 p-6 h-full flex flex-col justify-center">
                    <h1 className="text-2xl font-bold text-white">Dashboard ECHO-LINE</h1>
                    <p className="text-gray-300 text-sm mt-1">Systeme Intelligent de Maintenance Predictive - Vue d'ensemble</p>
                    <p className="text-gray-500 text-xs mt-2">Derniere mise a jour: {new Date().toLocaleString('fr-FR')}</p>
                </div>
            </div>

            {/* KPIs */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                {kpis.map((kpi, i) => (
                    <div key={i} className="bg-[#111827] border border-[#374151] rounded-xl p-5 hover:border-blue-500/30 transition-all">
                        <div className="flex items-start justify-between">
                            <div>
                                <p className="text-gray-400 text-xs font-medium uppercase tracking-wider">{kpi.label}</p>
                                <p className="text-3xl font-bold text-white mt-1">{kpi.value}</p>
                                <p className="text-xs text-gray-500 mt-1">{kpi.sub}</p>
                            </div>
                            <div className={`w-10 h-10 rounded-lg bg-${kpi.color}-500/20 flex items-center justify-center`}>
                                <kpi.icon className={`w-5 h-5 text-${kpi.color}-400`} />
                            </div>
                        </div>
                        <div className="mt-3 h-10">
                            <ResponsiveContainer width="100%" height="100%">
                                <AreaChart data={kpi.sparkData}>
                                    <Area type="monotone" dataKey="v" stroke="#3B82F6" fill="#3B82F6" fillOpacity={0.1} strokeWidth={1.5} />
                                </AreaChart>
                            </ResponsiveContainer>
                        </div>
                    </div>
                ))}
            </div>

            <div className="bg-[#111827] border border-[#374151] rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-gray-300">
                    Graphes détaillés disponibles dans <span className="text-blue-300">Equipements</span> et <span className="text-blue-300">Historique</span>.
                </p>
                <div className="flex items-center gap-2">
                    <Button
                        variant="outline"
                        size="sm"
                        className="border-[#374151] text-gray-300 hover:bg-[#1F2937]"
                        onClick={() => navigate('/equipment')}
                    >
                        Ouvrir Equipements
                    </Button>
                    <Button
                        variant="outline"
                        size="sm"
                        className="border-[#374151] text-gray-300 hover:bg-[#1F2937]"
                        onClick={() => navigate('/metrics')}
                    >
                        Ouvrir Historique
                    </Button>
                </div>
            </div>

            {/* AI Network Prediction */}
            <div className="bg-[#111827] border border-[#374151] rounded-xl p-5">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
                    <h2 className="text-white font-semibold">AI Network Prediction</h2>
                    <span className="text-xs text-gray-500">Auto-refresh: 30s</span>
                </div>

                {aiLoading ? (
                    <div className="flex items-center gap-3 rounded-lg border border-[#374151] bg-[#0F172A] px-4 py-3">
                        <div className="h-4 w-4 animate-spin rounded-full border-2 border-blue-400 border-t-transparent" />
                        <p className="text-sm text-gray-300">Chargement des predictions AI...</p>
                    </div>
                ) : aiError ? (
                    <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3">
                        <p className="text-sm text-red-200">Backend AI unreachable: {aiError}</p>
                    </div>
                ) : (
                    <div className="space-y-4">
                        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
                            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-4">
                                <p className="text-xs uppercase tracking-wide text-emerald-300">Normal Hosts</p>
                                <p className="text-2xl font-bold text-emerald-200 mt-1">{normalHostsCount}</p>
                            </div>
                            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4">
                                <p className="text-xs uppercase tracking-wide text-amber-300">Risk Hosts</p>
                                <p className="text-2xl font-bold text-amber-200 mt-1">{riskHostsCount}</p>
                            </div>
                            <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-4">
                                <p className="text-xs uppercase tracking-wide text-red-300">Problem Hosts</p>
                                <p className="text-2xl font-bold text-red-200 mt-1">{problemHostsCount}</p>
                            </div>
                            <div className="rounded-lg border border-red-500/30 bg-[#0F172A] p-4">
                                <p className="text-xs uppercase tracking-wide text-gray-400">Most Critical Host</p>
                                <p className="text-sm font-semibold text-white mt-1">
                                    {mostCriticalHost ? mostCriticalHost.hostName : 'No critical host'}
                                </p>
                                <p className="text-xs text-gray-400 mt-1">
                                    {mostCriticalHost ? `Confidence: ${formatAIConfidence(mostCriticalHost.decision?.confidence)}` : 'No host with problem status'}
                                </p>
                            </div>
                        </div>
                        <p className="text-xs text-gray-500">
                            Summary uses final AI+Zabbix decision across {aiRows.length} hosts.
                        </p>
                        <div className="rounded-lg border border-[#374151] bg-[#0F172A] p-3">
                            <div className="flex flex-wrap items-center gap-2">
                                <div className="relative min-w-[220px] flex-1">
                                    <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-500" />
                                    <Input
                                        value={aiSearch}
                                        onChange={(event) => setAiSearch(event.target.value)}
                                        placeholder="Search host, role, issue, action..."
                                        className="h-9 border-[#374151] bg-[#111827] pl-9 text-gray-200 placeholder:text-gray-500"
                                    />
                                </div>
                                {(['all', 'problem', 'risk_before_problem', 'normal'] as AITableFilter[]).map((value) => (
                                    <Button
                                        key={value}
                                        variant="outline"
                                        size="sm"
                                        className={`h-8 border-[#374151] px-3 text-xs ${
                                            aiFilter === value
                                                ? 'bg-blue-500/20 text-blue-300'
                                                : 'bg-transparent text-gray-300 hover:bg-[#1F2937]'
                                        }`}
                                        onClick={() => setAiFilter(value)}
                                    >
                                        {value === 'all' ? 'All' : value}
                                    </Button>
                                ))}
                                {(aiSearch || aiFilter !== 'all') && (
                                    <Button
                                        variant="outline"
                                        size="sm"
                                        className="h-8 border-[#374151] px-3 text-xs text-gray-300 hover:bg-[#1F2937]"
                                        onClick={() => {
                                            setAiSearch('');
                                            setAiFilter('all');
                                        }}
                                    >
                                        Clear
                                    </Button>
                                )}
                            </div>
                            <p className="mt-2 text-xs text-gray-500">
                                Showing {filteredAiRows.length} / {aiRows.length} hosts
                            </p>
                        </div>

                        <div className="overflow-x-auto">
                            <table className="w-full min-w-[980px] text-sm">
                                <thead>
                                    <tr className="text-left text-gray-400 border-b border-[#374151]">
                                        <th className="py-2 pr-4 font-medium">Host</th>
                                        <th className="py-2 pr-4 font-medium">Role</th>
                                        <th className="py-2 pr-4 font-medium">AI Status</th>
                                        <th className="py-2 pr-4 font-medium">Confidence</th>
                                        <th className="py-2 pr-4 font-medium">Main Issue</th>
                                        <th className="py-2 font-medium">Recommended Action</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {filteredAiRows.length === 0 ? (
                                        <tr>
                                            <td colSpan={6} className="py-6 text-center text-gray-500">
                                                No hosts match the current filter
                                            </td>
                                        </tr>
                                    ) : (
                                        filteredAiRows.map((aiRow) => {
                                            const isExpanded = expandedAIDetailRow === aiRow.key;
                                            const predictionLabel = aiRow.predictionResult?.prediction;
                                            const probabilities = aiRow.predictionResult?.probabilities;
                                            const probabilitiesText = probabilities === undefined || probabilities === null
                                                ? '-'
                                                : typeof probabilities === 'string'
                                                    ? probabilities
                                                    : JSON.stringify(probabilities, null, 2);

                                            return (
                                                <Fragment key={aiRow.key}>
                                                    <tr className="border-b border-[#1F2937] text-gray-200">
                                                        <td className="py-3 pr-4">{aiRow.hostName}</td>
                                                        <td className="py-3 pr-4 text-gray-300">{aiRow.hostRole}</td>
                                                        <td className="py-3 pr-4">
                                                            <span className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${getAIStatusBadge(aiRow.status)}`}>
                                                                {aiRow.status === 'unknown' ? '-' : aiRow.status}
                                                            </span>
                                                            {aiRow.isRuleOverride && (
                                                                <span className="ml-2 inline-flex rounded-full border border-sky-500/40 bg-sky-500/10 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-sky-300">
                                                                    override
                                                                </span>
                                                            )}
                                                        </td>
                                                        <td className="py-3 pr-4 text-gray-300">{formatAIConfidence(aiRow.decision?.confidence)}</td>
                                                        <td className="py-3 pr-4 text-gray-300">{aiRow.mainIssue}</td>
                                                        <td className="py-3">
                                                            <div className="flex items-center justify-between gap-2">
                                                                <span className="text-gray-300">{aiRow.recommendedAction}</span>
                                                                <Button
                                                                    variant="outline"
                                                                    size="sm"
                                                                    className="h-7 border-[#374151] bg-transparent px-2 text-xs text-gray-200 hover:bg-[#1F2937]"
                                                                    onClick={() => setExpandedAIDetailRow(isExpanded ? null : aiRow.key)}
                                                                >
                                                                    {isExpanded ? 'Hide' : 'Details'}
                                                                </Button>
                                                            </div>
                                                        </td>
                                                    </tr>

                                                    {isExpanded && (
                                                        <tr className="border-b border-[#1F2937] bg-[#0F172A]/80">
                                                            <td colSpan={6} className="px-4 py-4">
                                                                <div className="rounded-lg border border-[#374151] bg-[#0B1120] p-4">
                                                                    <div className="grid grid-cols-1 gap-3 text-xs text-gray-300 md:grid-cols-2">
                                                                        <div><span className="text-gray-500">final_decision.source:</span> {aiRow.decision?.source || '-'}</div>
                                                                        <div><span className="text-gray-500">final_decision.reason:</span> {aiRow.decision?.reason || '-'}</div>
                                                                        <div><span className="text-gray-500">fault.fault_id:</span> {aiRow.decision?.fault?.fault_id || '-'}</div>
                                                                        <div><span className="text-gray-500">fault.fault_name:</span> {aiRow.decision?.fault?.fault_name || '-'}</div>
                                                                        <div><span className="text-gray-500">fault.fault_scope:</span> {aiRow.decision?.fault?.fault_scope || '-'}</div>
                                                                        <div><span className="text-gray-500">fault.interface_name:</span> {aiRow.decision?.fault?.interface_name || '-'}</div>
                                                                        <div><span className="text-gray-500">fault.suspected_peer_host:</span> {aiRow.decision?.fault?.suspected_peer_host || '-'}</div>
                                                                        <div><span className="text-gray-500">fault.cause:</span> {aiRow.decision?.fault?.cause || aiRow.rowError || '-'}</div>
                                                                        <div><span className="text-gray-500">fault.maintenance:</span> {aiRow.decision?.fault?.maintenance || '-'}</div>
                                                                        <div><span className="text-gray-500">nearest_problem:</span> {aiRow.nearestProblem || '-'}</div>
                                                                        <div><span className="text-gray-500">open_problems_count:</span> {aiRow.openProblemsCount}</div>
                                                                        <div className="md:col-span-2"><span className="text-gray-500">open_problems:</span> {aiRow.openProblems.length > 0 ? aiRow.openProblems.join(' | ') : '-'}</div>
                                                                        <div><span className="text-gray-500">related_open_problems_count:</span> {aiRow.relatedOpenProblemsCount}</div>
                                                                        <div className="md:col-span-2"><span className="text-gray-500">related_open_problems:</span> {aiRow.relatedOpenProblems.length > 0 ? aiRow.relatedOpenProblems.join(' | ') : '-'}</div>
                                                                        <div><span className="text-gray-500">prediction_result.prediction:</span> {predictionLabel ? String(predictionLabel) : '-'}</div>
                                                                        <div className="md:col-span-2">
                                                                            <p className="text-gray-500 mb-1">prediction_result.probabilities:</p>
                                                                            <pre className="max-h-40 overflow-auto rounded-md border border-[#374151] bg-[#111827] p-2 text-[11px] leading-relaxed text-gray-200">
                                                                                {probabilitiesText}
                                                                            </pre>
                                                                        </div>
                                                                    </div>
                                                                </div>
                                                            </td>
                                                        </tr>
                                                    )}
                                                </Fragment>
                                            );
                                        })
                                    )}
                                </tbody>
                            </table>
                        </div>
                    </div>
                )}

                {!aiLoading && !aiError && aiLastUpdated && (
                    <p className="text-xs text-gray-500 mt-3">
                        Derniere mise a jour AI: {new Date(aiLastUpdated).toLocaleString('fr-FR')}
                    </p>
                )}
            </div>

            {/* Status Overview + Recent Alerts */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* Equipment Status */}
                <div className="bg-[#111827] border border-[#374151] rounded-xl p-5">
                    <div className="flex items-center justify-between mb-4">
                        <h2 className="text-white font-semibold">Etat des Equipements</h2>
                        <Button variant="ghost" size="sm" className="text-blue-400 hover:text-blue-300 hover:bg-blue-500/10" onClick={() => navigate('/equipment')}>
                            Voir tout <ChevronRight className="w-4 h-4 ml-1" />
                        </Button>
                    </div>
                    <div className="grid grid-cols-2 gap-3 mb-4">
                        <div className="bg-emerald-500/10 border border-emerald-500/20 rounded-lg p-3 text-center">
                            <CheckCircle className="w-5 h-5 text-emerald-400 mx-auto mb-1" />
                            <p className="text-2xl font-bold text-emerald-400">{onlineCount}</p>
                            <p className="text-xs text-gray-400">En ligne</p>
                        </div>
                        <div className="bg-amber-500/10 border border-amber-500/20 rounded-lg p-3 text-center">
                            <AlertTriangle className="w-5 h-5 text-amber-400 mx-auto mb-1" />
                            <p className="text-2xl font-bold text-amber-400">{warningCount}</p>
                            <p className="text-xs text-gray-400">Avertissement</p>
                        </div>
                        <div className="bg-red-500/10 border border-red-500/20 rounded-lg p-3 text-center">
                            <XCircle className="w-5 h-5 text-red-400 mx-auto mb-1" />
                            <p className="text-2xl font-bold text-red-400">{criticalOrOfflineCount}</p>
                            <p className="text-xs text-gray-400">Critique/Hors ligne</p>
                        </div>
                        <div className="bg-blue-500/10 border border-blue-500/20 rounded-lg p-3 text-center">
                            <Server className="w-5 h-5 text-blue-400 mx-auto mb-1" />
                            <p className="text-2xl font-bold text-blue-400">{totalEquipment}</p>
                            <p className="text-xs text-gray-400">Total</p>
                        </div>
                    </div>
                    {/* Equipment list preview */}
                    <div className="space-y-2">
                        {equipment.filter(e => e.status !== 'online').slice(0, 4).map(eq => (
                            <div key={eq.id} className="flex items-center justify-between bg-[#1F2937] rounded-lg px-3 py-2">
                                <div className="flex items-center gap-2">
                                    <span className="text-lg">{getEquipmentIcon(eq.type)}</span>
                                    <div>
                                        <p className="text-white text-sm font-medium">{eq.name}</p>
                                        <p className="text-gray-500 text-xs">{getEquipmentTypeLabel(eq.type)} - {eq.ip_address}</p>
                                    </div>
                                </div>
                                <div className="flex items-center gap-2">
                                    <span className={`text-xs px-2 py-0.5 rounded-full border ${getStatusBg(eq.status)}`}>
                                        {eq.status}
                                    </span>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>

                {/* Recent Alerts */}
                <div className="bg-[#111827] border border-[#374151] rounded-xl p-5">
                    <div className="flex items-center justify-between mb-4">
                        <h2 className="text-white font-semibold">Alertes </h2>
                        <Button variant="ghost" size="sm" className="text-blue-400 hover:text-blue-300 hover:bg-blue-500/10" onClick={() => navigate('/alerts')}>
                            Voir tout <ChevronRight className="w-4 h-4 ml-1" />
                        </Button>
                    </div>
                    <div className="space-y-2 max-h-[350px] overflow-y-auto pr-1">
                        {alerts.filter(a => !a.is_resolved).slice(0, 8).map(alert => {
                            const eq = equipment.find(e => e.id === alert.equipment_id);
                            return (
                                <div key={alert.id} className="bg-[#1F2937] rounded-lg px-3 py-2.5">
                                    <div className="flex items-start justify-between">
                                        <div className="flex items-start gap-2 flex-1 min-w-0">
                                            <span className={`text-xs px-2 py-0.5 rounded-full border flex-shrink-0 mt-0.5 ${getSeverityBg(alert.severity)}`}>
                                                {alert.severity}
                                            </span>
                                            <div className="min-w-0">
                                                <p className="text-white text-sm leading-tight">{alert.message}</p>
                                                <p className="text-gray-500 text-xs mt-1">
                                                    {eq?.name || `Equipement #${alert.equipment_id}`} - {new Date(alert.created_at).toLocaleString('fr-FR', { hour: '2-digit', minute: '2-digit' })}
                                                </p>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            );
                        })}
                    </div>
                </div>
            </div>

            {/* Maintenance Recommendations Preview */}
            <div className="bg-[#111827] border border-[#374151] rounded-xl p-5">
                <div className="flex items-center justify-between mb-4">
                    <h2 className="text-white font-semibold">Recommandations de Maintenance en Attente</h2>
                    <Button variant="ghost" size="sm" className="text-blue-400 hover:text-blue-300 hover:bg-blue-500/10" onClick={() => navigate('/maintenance')}>
                        Gerer <ChevronRight className="w-4 h-4 ml-1" />
                    </Button>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                    {recommendations.filter(r => r.status === 'pending').slice(0, 3).map(rec => {
                        const eq = equipment.find(e => e.id === rec.equipment_id);
                        return (
                            <div key={rec.id} className="bg-[#1F2937] border border-[#374151] rounded-lg p-4">
                                <div className="flex items-center justify-between mb-2">
                                    <span className={`text-xs px-2 py-0.5 rounded-full border ${getPriorityBg(rec.priority)}`}>
                                        {rec.priority === 'high' ? 'Haute' : rec.priority === 'medium' ? 'Moyenne' : 'Basse'}
                                    </span>
                                    <span className="text-gray-500 text-xs">{rec.estimated_downtime}</span>
                                </div>
                                <p className="text-white text-sm font-medium mb-1">{eq?.name || `Equipement #${rec.equipment_id}`}</p>
                                <p className="text-gray-400 text-xs line-clamp-2">{rec.description}</p>
                            </div>
                        );
                    })}
                </div>
            </div>
        </div>
    );
}

function getPriorityBg(priority: string) {
    switch (priority) {
        case 'high': return 'bg-red-500/20 text-red-400 border-red-500/30';
        case 'medium': return 'bg-amber-500/20 text-amber-400 border-amber-500/30';
        case 'low': return 'bg-blue-500/20 text-blue-400 border-blue-500/30';
        default: return 'bg-gray-500/20 text-gray-400 border-gray-500/30';
    }
}


