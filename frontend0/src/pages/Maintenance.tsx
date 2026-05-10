import { useState, useEffect, useCallback, useMemo } from 'react';
import { client } from '../lib/api';
import type { AutoRemediationPlan } from '../lib/api';
import type { MaintenanceRecommendation, Equipment as EquipmentType } from '../lib/types';
import { getPriorityBg, getEquipmentIcon, getActionTypeLabel, getStatusLabel, getEquipmentTypeLabel } from '../lib/types';
import { XCircle, Zap, Clock, Wrench, PlayCircle, ShieldCheck, AlertTriangle } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { useIngestionAutoRefresh } from '../lib/useIngestionAutoRefresh';

type AutoPlanCandidate = {
    host_id?: number;
    host?: string;
    technical_host?: string;
    problem_category?: string;
    host_policy?: {
        mode?: string | null;
        effective_mode?: string | null;
    } | null;
    status?: string;
    fault?: {
        fault_id?: string;
        fault_name?: string;
    } | null;
    remediation?: {
        eligible?: boolean;
        action?: string;
        reason?: string;
        target_host?: string;
        interface_name?: string;
        interface_name_raw?: string;
    } | null;
};

type SingleAutomationLog = {
    id: string;
    at: string;
    recommendationId: number;
    host: string;
    interfaceName: string;
    success: boolean;
    stdout: string;
    stderr: string;
    error: string;
    mode: 'once' | 'always';
};

type MaintenanceMode = 'auto_always' | 'ignored';

type MaintenancePolicyEntry = {
    key: string;
    host: string;
    category: string;
    mode: MaintenanceMode;
    updatedAt: string;
    updatedBy: string;
};

type MaintenancePolicyStore = Record<string, MaintenancePolicyEntry>;

const normalizeHostKey = (value: string | null | undefined) =>
    String(value || '')
        .trim()
        .toLowerCase()
        .replace(/[^a-z0-9]/g, '');

const normalizeCategory = (value: string | null | undefined) =>
    String(value || '')
        .trim()
        .toUpperCase();

const INTERFACE_FROM_TEXT_PATTERN = /\binterface\s+([a-z][a-z0-9-]*\d+(?:\/\d+)*(?:\.\d+)?)/i;

function extractInterfaceFromText(text: string | null | undefined): string {
    const source = String(text || '');
    const match = source.match(INTERFACE_FROM_TEXT_PATTERN);
    if (!match || !match[1]) return '';
    return String(match[1]).trim();
}

function toLogText(value: unknown): string {
    if (typeof value === 'string') return value.trim();
    if (value === null || value === undefined) return '';
    try {
        return JSON.stringify(value);
    } catch {
        return String(value);
    }
}

function normalizePolicyEntry(value: unknown): MaintenancePolicyEntry | null {
    if (!value || typeof value !== 'object') return null;
    const row = value as Record<string, unknown>;
    const key = String(row.key || '').trim();
    const host = String(row.host || '').trim().toLowerCase();
    const category = normalizeCategory(String(row.category || ''));
    const mode = String(row.mode || '').trim() as MaintenanceMode;
    if (mode !== 'auto_always' && mode !== 'ignored') return null;
    if (!key || !host || !category) return null;
    return {
        key,
        host,
        category,
        mode,
        updatedAt: String(row.updatedAt || row.updated_at || new Date().toISOString()),
        updatedBy: String(row.updatedBy || row.updated_by || 'system'),
    };
}

export default function Maintenance() {
    const [recommendations, setRecommendations] = useState<MaintenanceRecommendation[]>([]);
    const [equipment, setEquipment] = useState<EquipmentType[]>([]);
    const [loading, setLoading] = useState(true);
    const [filterStatus, setFilterStatus] = useState('all');
    const [filterPriority, setFilterPriority] = useState('all');
    const [page, setPage] = useState(1);
    const [hasNextPage, setHasNextPage] = useState(false);
    const [autoRunning, setAutoRunning] = useState(false);
    const [automatingById, setAutomatingById] = useState<Record<number, boolean>>({});
    const [singleAutomationLogs, setSingleAutomationLogs] = useState<SingleAutomationLog[]>([]);
    const [backendAutomationLogs, setBackendAutomationLogs] = useState<Array<Record<string, unknown>>>([]);
    const [policyStore, setPolicyStore] = useState<MaintenancePolicyStore>({});
    const [policyRules, setPolicyRules] = useState<MaintenancePolicyEntry[]>([]);
    const [autoPlan, setAutoPlan] = useState<AutoRemediationPlan | null>(null);
    const [autoSummary, setAutoSummary] = useState<{
        mode: 'plan' | 'execute';
        planCount: number;
        actionableCount: number;
        selectedCount: number;
        successCount: number;
        failureCount: number;
        escalationCount: number;
        skippedReason: string | null;
        at: string;
    } | null>(null);
    const backendAutoEnabled = Boolean(autoPlan?.settings?.enabled);
    const backendAutoAfterIngestion = Boolean(autoPlan?.settings?.run_after_ingestion);
    const backendAutoIntervalSeconds = Math.max(
        1,
        Number(autoPlan?.settings?.ingestion_interval_seconds || 30),
    );
    const pageSize = 6;

    const loadData = useCallback(async () => {
        try {
            const offset = (page - 1) * pageSize;
            const [recRes, eqRes] = await Promise.all([
                client.entities.maintenance_recommendations.query({
                    query: {
                        status: filterStatus,
                        priority: filterPriority,
                    },
                    sort: '-created_at',
                    limit: pageSize + 1,
                    offset,
                }),
                client.entities.equipment.query({ query: {}, limit: 50 }),
            ]);

            const rows = recRes.data?.items || [];
            setHasNextPage(rows.length > pageSize);
            setRecommendations(rows.slice(0, pageSize));
            setEquipment(eqRes.data?.items || []);
        } catch (e) {
            console.error(e);
        } finally {
            setLoading(false);
        }
    }, [filterPriority, filterStatus, page]);

    const loadAutoPlan = useCallback(async () => {
        try {
            const plan = await client.system.ansible.autoRemediation.plan();
            setAutoPlan(plan || null);
        } catch (e) {
            console.error(e);
        }
    }, []);

    const loadAutoHistory = useCallback(async () => {
        try {
            const rows = await client.system.ansible.autoRemediation.history(100);
            setBackendAutomationLogs(Array.isArray(rows) ? rows : []);
        } catch (e) {
            console.error(e);
        }
    }, []);

    const loadPolicies = useCallback(async () => {
        try {
            const payload = await client.system.ansible.autoRemediation.policies();
            const rules = Array.isArray(payload?.rules)
                ? payload.rules
                    .map((row) => normalizePolicyEntry(row))
                    .filter((row): row is MaintenancePolicyEntry => Boolean(row))
                : [];
            const nextStore: MaintenancePolicyStore = {};
            rules.forEach((row) => {
                nextStore[row.key] = row;
            });
            setPolicyRules(rules);
            setPolicyStore(nextStore);
        } catch (e) {
            console.error(e);
        }
    }, []);

    const refreshAll = useCallback(async () => {
        await Promise.all([
            loadData(),
            loadAutoPlan(),
            loadPolicies(),
            loadAutoHistory(),
        ]);
    }, [loadData, loadAutoPlan, loadPolicies, loadAutoHistory]);

    useEffect(() => {
        void refreshAll();
    }, [refreshAll]);

    useIngestionAutoRefresh(refreshAll, 30000);

    useEffect(() => {
        setPage(1);
    }, [filterStatus, filterPriority]);

    const setPolicyMode = useCallback(async (args: {
        host: string;
        category: string;
        mode: MaintenanceMode | null;
    }) => {
        const host = String(args.host || '').trim().toLowerCase();
        const category = normalizeCategory(args.category);
        if (!host || !category) {
            throw new Error('host/category policy key is missing');
        }

        if (args.mode === null) {
            await client.system.ansible.autoRemediation.removePolicy({ host, category });
        } else {
            await client.system.ansible.autoRemediation.setPolicy({
                host,
                category,
                mode: args.mode,
                updated_by: 'frontend',
            });
        }
        await loadPolicies();
    }, [loadPolicies]);

    const planCandidates = useMemo(() => {
        if (!Array.isArray(autoPlan?.candidates)) {
            return [] as AutoPlanCandidate[];
        }
        return autoPlan.candidates as AutoPlanCandidate[];
    }, [autoPlan]);

    const candidateByHostId = useMemo(() => {
        const map = new Map<number, AutoPlanCandidate>();
        planCandidates.forEach((candidate) => {
            const hostId = Number(candidate.host_id);
            if (Number.isFinite(hostId)) {
                map.set(hostId, candidate);
            }
        });
        return map;
    }, [planCandidates]);

    const candidateByHostKey = useMemo(() => {
        const map = new Map<string, AutoPlanCandidate>();
        planCandidates.forEach((candidate) => {
            [candidate.host, candidate.technical_host].forEach((hostName) => {
                const key = normalizeHostKey(hostName);
                if (!key) return;
                if (!map.has(key)) {
                    map.set(key, candidate);
                }
            });
        });
        return map;
    }, [planCandidates]);

    const getEquipmentName = useCallback(
        (id: number) => equipment.find((e) => e.id === id)?.name || `#${id}`,
        [equipment],
    );

    const getEquipmentData = useCallback(
        (id: number) => equipment.find((e) => e.id === id),
        [equipment],
    );

    const topSkipReasons = useMemo(() => {
        const counters = new Map<string, number>();
        planCandidates.forEach((candidate) => {
            const remediation = candidate.remediation || {};
            if (remediation.eligible) return;
            const reason = String(remediation.reason || 'Manual review required');
            counters.set(reason, (counters.get(reason) || 0) + 1);
        });

        return Array.from(counters.entries())
            .sort((a, b) => b[1] - a[1])
            .slice(0, 3);
    }, [planCandidates]);

    const resolvePolicyContext = useCallback((args: {
        recommendation: MaintenanceRecommendation;
        equipmentName: string;
        candidate?: AutoPlanCandidate;
    }) => {
        const { equipmentName, candidate } = args;
        const host = String(
            candidate?.host
            || candidate?.technical_host
            || equipmentName
            || '',
        ).trim().toLowerCase();
        const category = normalizeCategory(
            candidate?.problem_category
            || candidate?.fault?.fault_id
            || 'OTHER',
        );
        return { host, category };
    }, []);

    const getRecommendationPolicyEntry = useCallback((args: {
        recommendation: MaintenanceRecommendation;
        equipmentName: string;
        candidate?: AutoPlanCandidate;
    }) => {
        const context = resolvePolicyContext(args);
        const key = `${context.host}|${context.category}`;
        const byRule = normalizePolicyEntry(policyStore[key]);
        return { key, context, entry: byRule };
    }, [policyStore, resolvePolicyContext]);

    const autoAlwaysRules = useMemo(
        () => policyRules.filter((row) => row.mode === 'auto_always'),
        [policyRules],
    );

    const ignoredRules = useMemo(
        () => policyRules.filter((row) => row.mode === 'ignored'),
        [policyRules],
    );

    const resolveSingleRepairPayload = useCallback((args: {
        recommendation: MaintenanceRecommendation;
        equipmentName: string;
        candidate?: AutoPlanCandidate;
    }) => {
        const { recommendation, equipmentName, candidate } = args;
        const remediation = candidate?.remediation || {};
        const targetHost = String(remediation.target_host || equipmentName || '').trim();

        const interfaceFromRec = extractInterfaceFromText(recommendation.description);
        const interfaceFromCandidateRaw = String(remediation.interface_name_raw || '').trim();
        const interfaceFromCandidate = String(remediation.interface_name || '').trim();
        const interfaceName = interfaceFromRec || interfaceFromCandidateRaw || interfaceFromCandidate;

        return {
            targetHost,
            interfaceName,
        };
    }, []);

    const runAutoRemediation = async (execute: boolean) => {
        if (execute && Number(autoPlan?.actionable_count || 0) === 0) {
            toast.info('Aucune action eligible pour execution automatique');
            return;
        }

        try {
            setAutoRunning(true);
            const response = await client.system.ansible.autoRemediation.run({
                execute,
            });

            const summary = {
                mode: execute ? 'execute' as const : 'plan' as const,
                planCount: Number(response.plan_count || 0),
                actionableCount: Number(response.actionable_count || 0),
                selectedCount: Number(response.selected_actions_count || 0),
                successCount: Number(response.success_count || 0),
                failureCount: Number(response.failure_count || 0),
                escalationCount: Number(response.escalation_count || 0),
                skippedReason: response.skipped_reason || null,
                at: response.started_at || new Date().toISOString(),
            };
            setAutoSummary(summary);

            if (response.plan) {
                setAutoPlan(response.plan);
            } else {
                void loadAutoPlan();
            }

            if (execute) {
                if (summary.skippedReason) {
                    toast.warning(`Auto-remediation skipped: ${summary.skippedReason}`);
                } else if (summary.failureCount > 0) {
                    toast.warning(`Auto-remediation: ${summary.successCount} success, ${summary.failureCount} failed`);
                } else {
                    toast.success(`Auto-remediation executee (${summary.successCount} success)`);
                }
                void loadData();
                void loadAutoHistory();
            } else {
                toast.success(`Plan genere: ${summary.actionableCount} actions possibles`);
            }
        } catch (e) {
            const message = e instanceof Error ? e.message : 'Erreur auto-remediation';
            toast.error(message);
        } finally {
            setAutoRunning(false);
        }
    };

    const automateSingleRecommendation = useCallback(async (args: {
        recommendation: MaintenanceRecommendation;
        equipmentName: string;
        candidate?: AutoPlanCandidate;
        mode: 'once' | 'always';
    }) => {
        const { recommendation, equipmentName, candidate, mode } = args;
        const recId = Number(recommendation.id);

        if (automatingById[recId]) return;

        const { targetHost, interfaceName } = resolveSingleRepairPayload({
            recommendation,
            equipmentName,
            candidate,
        });

        if (!targetHost) {
            setSingleAutomationLogs((prev) => [
                {
                    id: `${Date.now()}-${recId}-missing-host`,
                    at: new Date().toISOString(),
                    recommendationId: recId,
                    host: '',
                    interfaceName: '',
                    success: false,
                    stdout: '',
                    stderr: '',
                    error: 'Host cible introuvable pour automatisation',
                    mode,
                },
                ...prev,
            ].slice(0, 30));
            toast.error('Host cible introuvable pour automatisation');
            return;
        }
        if (!interfaceName) {
            setSingleAutomationLogs((prev) => [
                {
                    id: `${Date.now()}-${recId}-missing-interface`,
                    at: new Date().toISOString(),
                    recommendationId: recId,
                    host: targetHost,
                    interfaceName: '',
                    success: false,
                    stdout: '',
                    stderr: '',
                    error: 'Interface introuvable dans cette panne',
                    mode,
                },
                ...prev,
            ].slice(0, 30));
            toast.error('Interface introuvable dans cette panne');
            return;
        }

        let alreadyLogged = false;
        setAutomatingById((prev) => ({ ...prev, [recId]: true }));
        try {
            const result = await client.system.ansible.repairInterface({
                target_host: targetHost,
                interface_name: interfaceName,
            });
            const stdout = toLogText(result.stdout);
            const stderr = toLogText(result.stderr);
            const errorText = toLogText(result.error);
            const success = result.success !== false && !errorText;
            const logEntry: SingleAutomationLog = {
                id: `${Date.now()}-${recId}`,
                at: new Date().toISOString(),
                recommendationId: recId,
                host: targetHost,
                interfaceName,
                success,
                stdout,
                stderr,
                error: errorText,
                mode,
            };
            setSingleAutomationLogs((prev) => [logEntry, ...prev].slice(0, 30));
            alreadyLogged = true;

            if (!success) {
                throw new Error(errorText || 'Ansible repair failed');
            }

            await client.entities.maintenance_recommendations.update({
                id: String(recommendation.id),
                data: {
                    status: mode === 'always' ? 'automated' : 'completed',
                    validated_by: 'system',
                    validated_at: new Date().toISOString(),
                    created_at: recommendation.created_at,
                    occurrence_count: recommendation.occurrence_count,
                },
            });

            toast.success(`Automatisation reussie: ${targetHost} / ${interfaceName}`);
            await refreshAll();
        } catch (e) {
            const message = e instanceof Error ? e.message : 'Erreur pendant automatisation';
            if (!alreadyLogged) {
                setSingleAutomationLogs((prev) => [
                    {
                        id: `${Date.now()}-${recId}-error`,
                        at: new Date().toISOString(),
                        recommendationId: recId,
                        host: targetHost,
                        interfaceName,
                        success: false,
                        stdout: '',
                        stderr: '',
                        error: message,
                        mode,
                    },
                    ...prev,
                ].slice(0, 30));
            }
            toast.error(message);
        } finally {
            setAutomatingById((prev) => ({ ...prev, [recId]: false }));
        }
    }, [automatingById, refreshAll, resolveSingleRepairPayload]);

    const runAutoAlwaysForRecommendation = useCallback(async (args: {
        recommendation: MaintenanceRecommendation;
        equipmentName: string;
        candidate?: AutoPlanCandidate;
    }) => {
        try {
            const policy = getRecommendationPolicyEntry({
                recommendation: args.recommendation,
                equipmentName: args.equipmentName,
                candidate: args.candidate,
            });
            await setPolicyMode({
                host: policy.context.host,
                category: policy.context.category,
                mode: 'auto_always',
            });
            await automateSingleRecommendation({
                recommendation: args.recommendation,
                equipmentName: args.equipmentName,
                candidate: args.candidate,
                mode: 'always',
            });
        } catch (e) {
            const message = e instanceof Error ? e.message : 'Failed to set auto always policy';
            toast.error(message);
        }
    }, [automateSingleRecommendation, getRecommendationPolicyEntry, setPolicyMode]);

    const ignoreRecommendation = useCallback(async (args: {
        recommendation: MaintenanceRecommendation;
        equipmentName: string;
        candidate?: AutoPlanCandidate;
    }) => {
        try {
            const policy = getRecommendationPolicyEntry({
                recommendation: args.recommendation,
                equipmentName: args.equipmentName,
                candidate: args.candidate,
            });
            await setPolicyMode({
                host: policy.context.host,
                category: policy.context.category,
                mode: 'ignored',
            });
            toast.info('Panne ignoree. Tu peux enlever ignore a tout moment.');
        } catch (e) {
            const message = e instanceof Error ? e.message : 'Failed to ignore policy';
            toast.error(message);
        }
    }, [getRecommendationPolicyEntry, setPolicyMode]);

    const unignoreRecommendation = useCallback(async (args: {
        recommendation: MaintenanceRecommendation;
        equipmentName: string;
        candidate?: AutoPlanCandidate;
    }) => {
        try {
            const policy = getRecommendationPolicyEntry({
                recommendation: args.recommendation,
                equipmentName: args.equipmentName,
                candidate: args.candidate,
            });
            await setPolicyMode({
                host: policy.context.host,
                category: policy.context.category,
                mode: null,
            });
            toast.success('Ignore retire.');
        } catch (e) {
            const message = e instanceof Error ? e.message : 'Failed to remove ignore policy';
            toast.error(message);
        }
    }, [getRecommendationPolicyEntry, setPolicyMode]);

    const occurrences = (rec: MaintenanceRecommendation) => Math.max(1, Number(rec.occurrence_count || 1));

    const pendingCount = recommendations
        .filter((r) => r.status === 'pending')
        .reduce((sum, rec) => sum + occurrences(rec), 0);
    const rejectedCount = recommendations
        .filter((r) => r.status === 'rejected')
        .reduce((sum, rec) => sum + occurrences(rec), 0);
    const completedCount = recommendations
        .filter((r) => r.status === 'completed')
        .reduce((sum, rec) => sum + occurrences(rec), 0);
    const automatedCount = recommendations
        .filter((r) => r.status === 'automated')
        .reduce((sum, rec) => sum + occurrences(rec), 0);

    const renderedAutomationLogs = useMemo(() => {
        const backendRows = backendAutomationLogs.map((row, index) => {
            const createdAt = String(row.created_at || row.started_at || '');
            const eventType = String(row.event_type || '').trim();
            const executed = row.executed === true || String(row.executed || '').toLowerCase() === 'true';
            const host = String(row.host || row.target_host || '');
            const interfaceName = String(row.interface_name || '');
            const success = eventType === 'admin_escalation'
                ? Boolean((row.notify_result as Record<string, unknown> | undefined)?.sent)
                : Boolean(row.success);
            const stdout = toLogText((row.ansible_result as Record<string, unknown> | undefined)?.stdout);
            const stderr = toLogText((row.ansible_result as Record<string, unknown> | undefined)?.stderr);
            const error = eventType === 'admin_escalation'
                ? toLogText((row.notify_result as Record<string, unknown> | undefined)?.reason)
                : toLogText(row.error);

            return {
                id: `backend-${index}-${createdAt}`,
                at: createdAt || new Date().toISOString(),
                host,
                interfaceName,
                success,
                stdout,
                stderr,
                error,
                mode: eventType === 'admin_escalation' ? 'escalation' : executed ? 'auto' : 'dry_run',
            };
        });

        const localRows = singleAutomationLogs.map((row) => ({
            id: `local-${row.id}`,
            at: row.at,
            host: row.host,
            interfaceName: row.interfaceName,
            success: row.success,
            stdout: row.stdout,
            stderr: row.stderr,
            error: row.error,
            mode: row.mode === 'always' ? 'auto_always' : 'manual_once',
        }));

        return [...localRows, ...backendRows]
            .sort((a, b) => new Date(b.at).getTime() - new Date(a.at).getTime())
            .slice(0, 120);
    }, [singleAutomationLogs, backendAutomationLogs]);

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
                <h1 className="text-2xl font-bold text-white">Maintenance Predictive</h1>
                <p className="text-gray-400 text-sm mt-1">Recommandations intelligentes et validation Human-in-the-Loop</p>
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <div className="bg-amber-500/10 border border-amber-500/20 rounded-xl p-4 text-center">
                    <Clock className="w-5 h-5 text-amber-400 mx-auto mb-1" />
                    <p className="text-2xl font-bold text-amber-400">{pendingCount}</p>
                    <p className="text-xs text-gray-400">En attente (page)</p>
                </div>
                <div className="bg-red-500/10 border border-red-500/20 rounded-xl p-4 text-center">
                    <XCircle className="w-5 h-5 text-red-400 mx-auto mb-1" />
                    <p className="text-2xl font-bold text-red-400">{rejectedCount}</p>
                    <p className="text-xs text-gray-400">Rejetees (page)</p>
                </div>
                <div className="bg-blue-500/10 border border-blue-500/20 rounded-xl p-4 text-center">
                    <Zap className="w-5 h-5 text-blue-400 mx-auto mb-1" />
                    <p className="text-2xl font-bold text-blue-400">{automatedCount}</p>
                    <p className="text-xs text-gray-400">Automatisees (page)</p>
                </div>
                <div className="bg-indigo-500/10 border border-indigo-500/20 rounded-xl p-4 text-center">
                    <Wrench className="w-5 h-5 text-indigo-400 mx-auto mb-1" />
                    <p className="text-2xl font-bold text-indigo-400">{completedCount}</p>
                    <p className="text-xs text-gray-400">Terminees (page)</p>
                </div>
            </div>

            <div className="flex flex-wrap gap-3">
                <Button
                    size="sm"
                    variant="outline"
                    className="border-blue-500/30 text-blue-300 hover:bg-blue-500/10"
                    onClick={() => void runAutoRemediation(false)}
                    disabled={autoRunning}
                >
                    <PlayCircle className="w-4 h-4 mr-1" />
                    Dry-run Auto
                </Button>
                <Button
                    size="sm"
                    className="bg-emerald-600 hover:bg-emerald-700 text-white"
                    onClick={() => void runAutoRemediation(true)}
                    disabled={autoRunning || Number(autoPlan?.actionable_count || 0) === 0}
                    title={Number(autoPlan?.actionable_count || 0) === 0 ? 'Aucune action eligible' : undefined}
                >
                    <ShieldCheck className="w-4 h-4 mr-1" />
                    Execute Auto
                </Button>
                <select
                    value={filterStatus}
                    onChange={(e) => setFilterStatus(e.target.value)}
                    className="bg-[#111827] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm"
                >
                    <option value="all">Tous les statuts</option>
                    <option value="pending">En attente</option>
                    <option value="rejected">Rejete</option>
                    <option value="automated">Automatise</option>
                    <option value="completed">Termine</option>
                </select>
                <select
                    value={filterPriority}
                    onChange={(e) => setFilterPriority(e.target.value)}
                    className="bg-[#111827] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm"
                >
                    <option value="all">Toutes priorites</option>
                    <option value="high">Haute</option>
                    <option value="medium">Moyenne</option>
                    <option value="low">Basse</option>
                </select>
            </div>

            <div className={`rounded-lg border px-3 py-2 text-xs ${backendAutoEnabled && backendAutoAfterIngestion
                ? 'bg-cyan-500/10 border-cyan-500/30 text-cyan-200'
                : 'bg-slate-500/10 border-slate-500/30 text-slate-300'
                }`}>
                {backendAutoEnabled && backendAutoAfterIngestion
                    ? `Auto backend actif: execution automatique toutes les ${backendAutoIntervalSeconds}s apres ingestion, meme si frontend est ferme.`
                    : "Auto backend desactive: active AUTO_REMEDIATION_ENABLED et AUTO_REMEDIATION_RUN_AFTER_INGESTION dans .env."}
            </div>

            {autoPlan && (
                <div className="bg-[#0B1220] border border-[#26324A] rounded-xl p-4 space-y-2">
                    <div className="flex flex-wrap items-center gap-3 text-xs">
                        <span className="text-cyan-300 font-semibold">Auto plan live</span>
                        <span className="text-gray-300">Detected: {Number(autoPlan.count || 0)}</span>
                        <span className="text-emerald-300">Eligible: {Number(autoPlan.actionable_count || 0)}</span>
                        <span className="text-amber-300">Manual review: {Math.max(0, Number(autoPlan.count || 0) - Number(autoPlan.actionable_count || 0))}</span>
                    </div>
                    {Number(autoPlan.actionable_count || 0) === 0 && topSkipReasons.length > 0 && (
                        <div className="space-y-1">
                            <p className="text-xs text-amber-300 flex items-center gap-2">
                                <AlertTriangle className="w-3.5 h-3.5" />
                                Top raisons why auto is blocked
                            </p>
                            {topSkipReasons.map(([reason, count]) => (
                                <p key={reason} className="text-xs text-gray-400">{count}x - {reason}</p>
                            ))}
                        </div>
                    )}
                </div>
            )}

            {autoSummary && (
                <div className="bg-[#0F172A] border border-[#334155] rounded-xl p-4">
                    <div className="flex flex-wrap items-center gap-4 text-xs text-gray-300">
                        <span className="text-blue-300 font-semibold">
                            {autoSummary.mode === 'execute' ? 'Execution' : 'Plan'}
                        </span>
                        <span>Hosts detectes: {autoSummary.planCount}</span>
                        <span>Actions possibles: {autoSummary.actionableCount}</span>
                        <span>Actions selectionnees: {autoSummary.selectedCount}</span>
                        <span>Success: {autoSummary.successCount}</span>
                        <span>Failed: {autoSummary.failureCount}</span>
                        <span>Escalations admin: {autoSummary.escalationCount}</span>
                        {autoSummary.skippedReason && (
                            <span className="text-amber-300">Skipped: {autoSummary.skippedReason}</span>
                        )}
                        <span className="text-gray-500">at {new Date(autoSummary.at).toLocaleString('fr-FR')}</span>
                    </div>
                </div>
            )}

            <div className="bg-[#0F172A] border border-[#334155] rounded-xl p-4 space-y-3">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div className="space-y-2">
                        <div className="flex items-center justify-between">
                            <p className="text-sm text-white font-semibold">Pannes Auto Always</p>
                            <span className="text-xs text-emerald-300">{autoAlwaysRules.length}</span>
                        </div>
                        {autoAlwaysRules.length === 0 ? (
                            <p className="text-xs text-gray-500">Aucune panne en auto always.</p>
                        ) : (
                            autoAlwaysRules.map((rule) => {
                                return (
                                    <div key={`always-${rule.key}`} className="text-xs text-gray-300 bg-[#111827] border border-[#374151] rounded px-3 py-2 flex items-center justify-between gap-3">
                                        <div className="min-w-0">
                                            <p className="text-sm text-gray-100 truncate">{rule.host}</p>
                                            <p className="text-[11px] text-gray-400 truncate">{rule.category}</p>
                                            <p className="text-[11px] text-gray-500">
                                                Maj: {new Date(rule.updatedAt || Date.now()).toLocaleString('fr-FR')}
                                            </p>
                                        </div>
                                        <Button
                                            size="sm"
                                            variant="outline"
                                            className="h-7 border-amber-500/30 text-amber-300 hover:bg-amber-500/10"
                                            onClick={() => {
                                                void setPolicyMode({
                                                    host: rule.host,
                                                    category: rule.category,
                                                    mode: null,
                                                }).catch((e) => {
                                                    const message = e instanceof Error ? e.message : 'Failed to stop always policy';
                                                    toast.error(message);
                                                });
                                            }}
                                        >
                                            Stop always
                                        </Button>
                                    </div>
                                );
                            })
                        )}
                    </div>
                    <div className="space-y-2">
                        <div className="flex items-center justify-between">
                            <p className="text-sm text-white font-semibold">Pannes Ignored</p>
                            <span className="text-xs text-amber-300">{ignoredRules.length}</span>
                        </div>
                        {ignoredRules.length === 0 ? (
                            <p className="text-xs text-gray-500">Aucune panne ignoree.</p>
                        ) : (
                            ignoredRules.map((rule) => {
                                return (
                                    <div key={`ignored-${rule.key}`} className="text-xs text-gray-300 bg-[#111827] border border-[#374151] rounded px-3 py-2 flex items-center justify-between gap-3">
                                        <div className="min-w-0">
                                            <p className="text-sm text-gray-100 truncate">{rule.host}</p>
                                            <p className="text-[11px] text-gray-400 truncate">{rule.category}</p>
                                            <p className="text-[11px] text-gray-500">
                                                Maj: {new Date(rule.updatedAt || Date.now()).toLocaleString('fr-FR')}
                                            </p>
                                        </div>
                                        <Button
                                            size="sm"
                                            variant="outline"
                                            className="h-7 border-blue-500/30 text-blue-300 hover:bg-blue-500/10"
                                            onClick={() => {
                                                void setPolicyMode({
                                                    host: rule.host,
                                                    category: rule.category,
                                                    mode: null,
                                                }).catch((e) => {
                                                    const message = e instanceof Error ? e.message : 'Failed to remove ignore policy';
                                                    toast.error(message);
                                                });
                                            }}
                                        >
                                            Remove ignore
                                        </Button>
                                    </div>
                                );
                            })
                        )}
                    </div>
                </div>
            </div>

            <div className="bg-[#0F172A] border border-[#334155] rounded-xl p-4 space-y-3">
                <div className="flex items-center justify-between">
                    <p className="text-sm text-white font-semibold">Automation Logs</p>
                    <p className="text-xs text-gray-400">{renderedAutomationLogs.length} entries</p>
                </div>
                {renderedAutomationLogs.length === 0 ? (
                    <p className="text-xs text-gray-500">No automation logs yet.</p>
                ) : (
                    <div className="space-y-2 max-h-64 overflow-auto pr-1">
                        {renderedAutomationLogs.map((log) => (
                            <div key={log.id} className="bg-[#111827] border border-[#374151] rounded-lg p-3">
                                <div className="flex flex-wrap items-center gap-2 text-xs">
                                    <span className={`px-2 py-0.5 rounded border ${log.success
                                        ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30'
                                        : 'bg-red-500/10 text-red-300 border-red-500/30'
                                        }`}>
                                        {log.success ? 'SUCCESS' : 'FAILED'}
                                    </span>
                                    <span className="px-2 py-0.5 rounded border bg-cyan-500/10 text-cyan-300 border-cyan-500/30">
                                        {log.mode === 'auto_always'
                                            ? 'AUTO ALWAYS'
                                            : log.mode === 'manual_once'
                                                ? 'AUTO ONCE'
                                                : log.mode === 'dry_run'
                                                    ? 'DRY RUN'
                                                    : log.mode === 'escalation'
                                                        ? 'ADMIN ESCALATION'
                                                        : 'AUTO'}
                                    </span>
                                    <span className="text-gray-300">{log.host} / {log.interfaceName}</span>
                                    <span className="text-gray-500">{new Date(log.at).toLocaleString('fr-FR')}</span>
                                </div>
                                {log.error && <p className="text-xs text-red-300 mt-1">error: {log.error}</p>}
                                {log.stdout && <p className="text-xs text-emerald-300 mt-1 whitespace-pre-wrap">stdout: {log.stdout}</p>}
                                {log.stderr && <p className="text-xs text-amber-300 mt-1 whitespace-pre-wrap">stderr: {log.stderr}</p>}
                            </div>
                        ))}
                    </div>
                )}
            </div>

            <div className="space-y-4">
                {recommendations.length === 0 ? (
                    <div className="bg-[#111827] border border-[#374151] rounded-xl p-12 text-center">
                        <Wrench className="w-12 h-12 text-gray-600 mx-auto mb-3" />
                        <p className="text-gray-400">Aucune recommandation trouvee</p>
                    </div>
                ) : (
                    recommendations.map((rec) => {
                        const eq = getEquipmentData(rec.equipment_id);
                        const equipmentName = getEquipmentName(rec.equipment_id);
                        const candidate =
                            candidateByHostId.get(rec.equipment_id) ||
                            candidateByHostKey.get(normalizeHostKey(equipmentName));
                        const autoEligible = Boolean(candidate?.remediation?.eligible);
                        const autoReason = candidate?.remediation?.reason || null;
                        const faultId = candidate?.fault?.fault_id || null;
                        const isAutomating = Boolean(automatingById[rec.id]);
                        const singlePayload = resolveSingleRepairPayload({
                            recommendation: rec,
                            equipmentName,
                            candidate,
                        });
                        const canAutomateSingle = Boolean(singlePayload.targetHost && singlePayload.interfaceName);
                        const policy = getRecommendationPolicyEntry({
                            recommendation: rec,
                            equipmentName,
                            candidate,
                        });
                        const policyMode = policy.entry?.mode || null;
                        const isIgnored = policyMode === 'ignored';
                        const isAutoAlways = policyMode === 'auto_always';

                        return (
                            <div key={rec.id} className="bg-[#111827] border border-[#374151] rounded-xl p-5 hover:border-blue-500/20 transition-all">
                                <div className="flex items-start justify-between gap-4">
                                    <div className="flex-1">
                                        <div className="flex flex-wrap items-center gap-2 mb-3">
                                            <span className={`text-xs px-2.5 py-1 rounded-full border ${getPriorityBg(rec.priority)}`}>
                                                {rec.priority === 'high' ? 'Haute' : rec.priority === 'medium' ? 'Moyenne' : 'Basse'}
                                            </span>
                                            <span className="text-xs px-2 py-0.5 rounded bg-[#1F2937] text-gray-400 border border-[#374151]">
                                                {getActionTypeLabel(rec.action_type)}
                                            </span>
                                            {occurrences(rec) > 1 && (
                                                <span className="text-xs px-2 py-0.5 rounded bg-blue-500/10 text-blue-300 border border-blue-500/30">
                                                    x{occurrences(rec)}
                                                </span>
                                            )}
                                            {candidate && (
                                                <span className={`text-xs px-2 py-0.5 rounded border ${autoEligible
                                                    ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30'
                                                    : 'bg-amber-500/10 text-amber-300 border-amber-500/30'
                                                    }`}>
                                                    {autoEligible ? 'Auto eligible' : 'Manual review'}
                                                </span>
                                            )}
                                            {faultId && (
                                                <span className="text-xs px-2 py-0.5 rounded bg-slate-500/10 text-slate-300 border border-slate-500/30">
                                                    {faultId}
                                                </span>
                                            )}
                                            {isAutoAlways && (
                                                <span className="text-xs px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-300 border border-emerald-500/30">
                                                    Auto always
                                                </span>
                                            )}
                                            {isIgnored && (
                                                <span className="text-xs px-2 py-0.5 rounded bg-gray-500/10 text-gray-300 border border-gray-500/30">
                                                    Ignored
                                                </span>
                                            )}
                                            <span className={`text-xs px-2 py-0.5 rounded border ${rec.status === 'pending' ? 'bg-amber-500/10 text-amber-400 border-amber-500/20' :
                                                rec.status === 'approved' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' :
                                                    rec.status === 'rejected' ? 'bg-red-500/10 text-red-400 border-red-500/20' :
                                                        rec.status === 'automated' ? 'bg-blue-500/10 text-blue-400 border-blue-500/20' :
                                                            'bg-indigo-500/10 text-indigo-400 border-indigo-500/20'
                                                }`}>
                                                {getStatusLabel(rec.status)}
                                            </span>
                                        </div>

                                        <div className="flex items-center gap-2 mb-2">
                                            <span className="text-lg">{eq ? getEquipmentIcon(eq.type) : '?'}</span>
                                            <span className="text-white font-semibold">{equipmentName}</span>
                                            {eq && <span className="text-gray-500 text-xs">({getEquipmentTypeLabel(eq.type)} - {eq.ip_address})</span>}
                                        </div>

                                        <p className="text-gray-300 text-sm mb-2">{rec.description}</p>
                                        <p className="text-gray-500 text-xs mb-2"><strong>Raison:</strong> {rec.reason}</p>
                                        {autoReason && (
                                            <p className="text-cyan-300/90 text-xs mb-2"><strong>Auto decision:</strong> {autoReason}</p>
                                        )}
                                        {canAutomateSingle && (
                                            <p className="text-emerald-300/90 text-xs mb-2">
                                                <strong>Auto target:</strong> {singlePayload.targetHost} / {singlePayload.interfaceName}
                                            </p>
                                        )}

                                        <div className="flex flex-wrap items-center gap-4 text-xs text-gray-500">
                                            <span>Temps d'arret estime: {rec.estimated_downtime}</span>
                                            <span>Cree le: {new Date(rec.created_at).toLocaleString('fr-FR')}</span>
                                            {rec.validated_by && <span>Valide par: {rec.validated_by}</span>}
                                        </div>
                                    </div>

                                    {rec.status !== 'rejected' && (
                                        <div className="flex flex-col gap-2 flex-shrink-0">
                                            {isIgnored ? (
                                                <Button
                                                    size="sm"
                                                    variant="outline"
                                                    className="border-blue-500/30 text-blue-300 hover:bg-blue-500/10"
                                                    onClick={() => void unignoreRecommendation({
                                                        recommendation: rec,
                                                        equipmentName,
                                                        candidate,
                                                    })}
                                                >
                                                    Remove ignore
                                                </Button>
                                            ) : (
                                                <>
                                                    <Button
                                                        size="sm"
                                                        variant="outline"
                                                        className="border-blue-500/30 text-blue-400 hover:bg-blue-500/10"
                                                        onClick={() => void automateSingleRecommendation({
                                                            recommendation: rec,
                                                            equipmentName,
                                                            candidate,
                                                            mode: 'once',
                                                        })}
                                                        disabled={isAutomating || !canAutomateSingle}
                                                        title={!canAutomateSingle ? 'Interface/host non detectes pour cette panne' : undefined}
                                                    >
                                                        <Zap className="w-4 h-4 mr-1" /> {isAutomating ? 'Auto once...' : 'Auto cette fois'}
                                                    </Button>
                                                    <Button
                                                        size="sm"
                                                        variant="outline"
                                                        className={`border-emerald-500/30 ${isAutoAlways ? 'text-emerald-200 bg-emerald-500/10' : 'text-emerald-400 hover:bg-emerald-500/10'}`}
                                                        onClick={() => void runAutoAlwaysForRecommendation({
                                                            recommendation: rec,
                                                            equipmentName,
                                                            candidate,
                                                        })}
                                                        disabled={isAutomating || !canAutomateSingle}
                                                        title={!canAutomateSingle ? 'Interface/host non detectes pour cette panne' : undefined}
                                                    >
                                                        <ShieldCheck className="w-4 h-4 mr-1" /> {isAutoAlways ? 'Auto always actif' : 'Auto always'}
                                                    </Button>
                                                    <Button
                                                        size="sm"
                                                        variant="outline"
                                                        className="border-amber-500/30 text-amber-300 hover:bg-amber-500/10"
                                                        onClick={() => void ignoreRecommendation({
                                                            recommendation: rec,
                                                            equipmentName,
                                                            candidate,
                                                        })}
                                                    >
                                                        <XCircle className="w-4 h-4 mr-1" /> Ignore
                                                    </Button>
                                                </>
                                            )}
                                        </div>
                                    )}
                                </div>
                            </div>
                        );
                    })
                )}
            </div>

            <div className="flex items-center justify-between pt-2">
                <p className="text-xs text-gray-500">Page {page}</p>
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
