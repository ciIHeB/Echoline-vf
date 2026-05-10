import { getAPIBaseURL } from './config';
import type {
    Alert,
    Equipment,
    EquipmentMetricCategory,
    HostMetricItem,
    HostMetricPoint,
    HostMetricsBundle,
    MaintenanceRecommendation,
    MetricHistory,
    NetworkConnection,
} from './types';

type QueryArgs = {
    query?: Record<string, unknown>;
    limit?: number;
    offset?: number;
    sort?: string;
};

type CreateArgs<T> = { data: T };
type UpdateArgs<T> = { id: string; data: Partial<T> };
type DeleteArgs = { id: string };

type ListResponse<T> = { data: { items: T[] } };
type ItemResponse<T> = { data: T };
type HostRole = 'switch' | 'router' | 'server' | 'pc';
type MonitorVia = 'auto' | 'snmp' | 'agent';
type EquipmentCreateInput = Pick<Equipment, 'name' | 'type' | 'ip_address'> &
    Partial<Pick<Equipment, 'location' | 'status'>> & {
        role?: HostRole;
        host?: string;
        dns?: string;
        port?: string;
        monitor_via?: MonitorVia;
        group_name?: string;
        template_name?: string;
        snmp_community?: string;
    };
type NetworkConnectionCreateInput = Omit<NetworkConnection, 'id'>;

interface BackendEnvelope<T> {
    success?: boolean;
    message?: string | null;
    count?: number;
    result?: T;
    results?: T[];
}

export type AIFinalDecisionStatus = 'normal' | 'risk_before_problem' | 'problem';

export interface AIFaultPayload {
    fault_id?: string | null;
    fault_name?: string | null;
    cause?: string | null;
    maintenance?: string | null;
    fault_scope?: string | null;
    impacted_entity?: string | null;
    interface_name?: string | null;
    suspected_peer_host?: string | null;
}

export interface AIFinalDecisionPayload {
    status?: AIFinalDecisionStatus | string | null;
    confidence?: number | null;
    source?: string | null;
    reason?: string | null;
    fault?: AIFaultPayload | null;
    related_open_problems_count?: number | null;
    related_open_problems?: string[] | null;
}

export interface AIHostPredictionResult {
    host?: {
        id?: number | null;
        host?: string | null;
        role?: string | null;
    } | null;
    nearest_problem?: string | null;
    open_problems_count?: number | null;
    open_problems?: string[] | null;
    prediction_result?: Record<string, unknown> | null;
    final_decision?: AIFinalDecisionPayload | null;
    error?: { message?: string | null } | string | null;
}

export interface AIPredictionsResponse {
    success?: boolean;
    count?: number;
    results?: AIHostPredictionResult[];
}

export interface AnsibleHealthResult {
    reachable?: boolean;
    method?: string;
    endpoint?: string;
    status_code?: number;
    response?: unknown;
}

export interface AnsibleRepairResult {
    success?: boolean;
    stdout?: string;
    stderr?: string;
    error?: string | null;
    [key: string]: unknown;
}

export interface AutoRemediationSettings {
    enabled?: boolean;
    run_after_ingestion?: boolean;
    ingestion_interval_seconds?: number;
    include_risk_before_problem?: boolean;
    min_confidence?: number;
    cooldown_seconds?: number;
    max_actions_per_run?: number;
    allowed_fault_ids?: string[];
}

export interface AutoRemediationPlan {
    generated_at?: string;
    count?: number;
    actionable_count?: number;
    candidates?: Array<Record<string, unknown>>;
    errors?: Array<Record<string, unknown>>;
    settings?: AutoRemediationSettings;
    policy_summary?: AutoRemediationPolicies;
}

export interface AutoRemediationRunResult {
    started_at?: string;
    execute?: boolean;
    skipped_reason?: string | null;
    plan_count?: number;
    actionable_count?: number;
    selected_actions_count?: number;
    success_count?: number;
    failure_count?: number;
    escalation_count?: number;
    escalations?: Array<Record<string, unknown>>;
    actions?: Array<Record<string, unknown>>;
    plan?: AutoRemediationPlan;
}

export interface AutoRemediationPolicyRule {
    key?: string;
    host?: string;
    category?: string;
    mode?: 'auto_always' | 'ignored' | string;
    updated_at?: string;
    updated_by?: string;
}

export interface AutoRemediationPolicies {
    count?: number;
    auto_always_count?: number;
    ignored_count?: number;
    rules?: AutoRemediationPolicyRule[];
    auto_always_rules?: AutoRemediationPolicyRule[];
    ignored_rules?: AutoRemediationPolicyRule[];
}

export interface AutoRemediationProblemCategory {
    category?: string;
    policy_mode?: 'auto' | 'semi_auto' | 'manual' | string;
    policy_reason?: string;
    playbook?: string;
    total_count?: number;
    open_count?: number;
    resolved_count?: number;
    hosts_count?: number;
    hosts?: string[];
    sample_problem_name?: string;
}

export interface AutoRemediationProblemCatalog {
    generated_at?: string;
    lookback_days?: number;
    window_start?: string;
    totals?: {
        events?: number;
        open?: number;
        resolved?: number;
    };
    categories?: AutoRemediationProblemCategory[];
}

interface HostRow {
    id: number;
    zabbix_host_id?: string | null;
    host?: string | null;
    name?: string | null;
    ip_address?: string | null;
    dns?: string | null;
    role?: string | null;
    location?: string | null;
    status?: string | number | null;
    availability?: string | number | null;
    snmp_available?: string | number | null;
    agent_available?: string | number | null;
    items_count?: number | null;
    open_problems_count?: number | null;
    latest_metric_clock?: number | null;
    last_seen_at?: string | null;
}

interface ProblemRow {
    id: number;
    host_id: number;
    name?: string | null;
    problem_name?: string | null;
    severity?: string | number | null;
    status?: string | null;
    acknowledged?: boolean | null;
    problem_clock?: string | number | null;
    resolved_clock?: string | number | null;
    occurrence_count?: number | null;
}

type RecommendationStatusEntry = {
    status: MaintenanceRecommendation['status'];
    updated_at?: string | null;
    last_alert_created_at?: string | null;
    occurrence_count?: number;
};

type RecommendationStatusStore = Record<
    string,
    MaintenanceRecommendation['status'] | RecommendationStatusEntry
>;

export interface AlertsSummary {
    generated_at: string;
    dedup_window_seconds: number;
    filters: {
        host_id: number | null;
        status: string | null;
    };
    totals: {
        alerts: number;
        critical: number;
        warning: number;
        info: number;
        occurrences: number;
    };
    hosts: {
        affected: number;
    };
}

interface HostHistoryPoint {
    history_id: number;
    item_id?: number;
    key: string;
    value?: number | string | null;
    raw_value?: string | null;
    display_value?: string | null;
    value_type?: number | string | null;
    clock: number | string;
    collected_at?: string | null;
}

interface HostLatestValuePoint {
    item_id?: number;
    key?: string | null;
    name?: string | null;
    metric_family?: string | null;
    interface_name?: string | null;
    raw_value?: string | null;
    display_value?: string | null;
    last_known_raw_value?: string | null;
    last_known_display_value?: string | null;
    value_type?: number | string | null;
    clock?: number | string | null;
    is_stale?: boolean | null;
    host_down?: boolean | null;
    data_state?: string | null;
}

interface TopologyLinkRow {
    id: number;
    src_host_id?: number | null;
    dst_host_id?: number | null;
    link_type?: string | null;
    is_active?: boolean | null;
}

interface HostItemsRow {
    id: number;
    zabbix_item_id?: string | number | null;
    key?: string | null;
    name?: string | null;
    interface_name?: string | null;
    metric_family?: string | null;
    value_type?: string | number | null;
    update_interval_sec?: string | number | null;
    latest_metric_clock?: string | number | null;
    latest_numeric_value?: string | number | null;
    latest_raw_value?: string | null;
    latest_display_value?: string | null;
    last_known_numeric_value?: string | number | null;
    last_known_raw_value?: string | null;
    last_known_display_value?: string | null;
    is_stale?: boolean | null;
    host_down?: boolean | null;
    data_state?: string | null;
}

interface HostItemsPayload {
    host?: {
        id?: number;
        host?: string | null;
        name?: string | null;
    };
    items?: HostItemsRow[];
}

interface HostCreateOptionsPayload {
    groups?: string[];
    templates?: string[];
    defaults_by_role?: Record<
        HostRole,
        {
            monitor_via?: MonitorVia;
            group_name?: string;
            template_name?: string;
            port?: string;
        }
    >;
}

const STORAGE_KEYS = {
    resolvedAlerts: 'echo_line_official_resolved_alert_ids',
    ignoredAlerts: 'echo_line_official_ignored_alert_ids',
    deletedAlerts: 'echo_line_official_deleted_alert_ids',
    recommendationStatus: 'echo_line_official_recommendation_status',
    localConnections: 'echo_line_official_local_connections',
    connectionOverrides: 'echo_line_official_connection_overrides',
    hiddenConnectionIds: 'echo_line_official_hidden_connection_ids',
};

const CACHE_TTL_MS = 15000;
const cache = new Map<string, { ts: number; value: unknown }>();
export const ECHOLINE_AUTO_REFRESH_EVENT = 'echoline:auto-refresh';

const HOST_NAME_ALIASES: Record<string, string> = {
    'iou1-core': 'sw-core',
    'sw-core': 'sw-core',
    'iou4-usine': 'sw-usine',
    'sw-usine': 'sw-usine',
    'iou5-storage': 'sw-storage',
    'sw-storage': 'sw-storage',
    r1: 'rtr1',
    rtr1: 'rtr1',
};

function aliasHostName(value: unknown): string {
    const text = String(value || '').trim();
    if (!text) return '';
    return HOST_NAME_ALIASES[text.toLowerCase()] || text;
}

function canonicalTechnicalHostName(value: unknown): string {
    return aliasHostName(value);
}

function canUseStorage() {
    return typeof window !== 'undefined' && typeof window.localStorage !== 'undefined';
}

function readStorage<T>(key: string, fallback: T): T {
    if (!canUseStorage()) return fallback;
    try {
        const raw = window.localStorage.getItem(key);
        if (!raw) return fallback;
        return JSON.parse(raw) as T;
    } catch {
        return fallback;
    }
}

function writeStorage<T>(key: string, value: T) {
    if (!canUseStorage()) return;
    try {
        window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
        // ignore localStorage write failures
    }
}

function emitAutoRefreshEvent() {
    if (typeof window === 'undefined') return;
    window.dispatchEvent(new Event(ECHOLINE_AUTO_REFRESH_EVENT));
}

function apiBase() {
    return getAPIBaseURL().replace(/\/+$/, '');
}

async function requestJSON<T>(path: string, init?: RequestInit): Promise<T> {
    const response = await fetch(`${apiBase()}${path}`, {
        ...init,
        headers: {
            'Content-Type': 'application/json',
            ...(init?.headers || {}),
        },
    });

    if (!response.ok) {
        const errorText = await response.text();
        throw new Error(`HTTP ${response.status} ${response.statusText}: ${errorText}`);
    }

    return response.json() as Promise<T>;
}

function cacheGet<T>(key: string): T | null {
    const found = cache.get(key);
    if (!found) return null;
    if (Date.now() - found.ts > CACHE_TTL_MS) {
        cache.delete(key);
        return null;
    }
    return found.value as T;
}

function cacheSet<T>(key: string, value: T) {
    cache.set(key, { ts: Date.now(), value });
}

function unwrapResults<T>(payload: BackendEnvelope<T>): T[] {
    if (Array.isArray(payload.results)) return payload.results;
    const result = payload.result as unknown;
    if (Array.isArray(result)) return result as T[];
    return [];
}

function unwrapResult<T>(payload: BackendEnvelope<T>): T | null {
    if (payload.result === undefined || payload.result === null) return null;
    return payload.result;
}

function toEpoch(value: unknown): number {
    const asNumber = Number(value);
    if (Number.isFinite(asNumber) && asNumber > 0) {
        if (asNumber > 1000000000000) {
            return Math.floor(asNumber / 1000);
        }
        return Math.floor(asNumber);
    }

    const asString = String(value || '').trim();
    if (!asString) return 0;
    const parsed = Date.parse(asString);
    if (!Number.isFinite(parsed)) return 0;
    return Math.floor(parsed / 1000);
}

function toISO(value: unknown): string {
    const epoch = toEpoch(value);
    if (epoch > 0) return new Date(epoch * 1000).toISOString();
    return new Date().toISOString();
}

function clampPercent(value: number): number {
    if (!Number.isFinite(value)) return 0;
    return Math.max(0, Math.min(100, Math.round(value)));
}

function parseSeverityRank(severity: unknown): number {
    const numeric = Number(severity);
    if (Number.isFinite(numeric)) {
        return Math.max(0, Math.min(5, Math.round(numeric)));
    }

    const value = String(severity || '').toLowerCase();
    if (value.includes('disaster')) return 5;
    if (value.includes('high') || value.includes('critical')) return 4;
    if (value.includes('average') || value.includes('medium')) return 3;
    if (value.includes('warning')) return 2;
    if (value.includes('info')) return 1;
    return 0;
}

function severityToAlertLevel(severity: unknown): Alert['severity'] {
    const rank = parseSeverityRank(severity);
    if (rank >= 4) return 'critical';
    if (rank >= 2) return 'warning';
    return 'info';
}

function getProblemTitle(problem: ProblemRow): string {
    return String(problem.problem_name || problem.name || '').trim();
}

function hasProblemKeyword(problem: ProblemRow, keywords: string[]): boolean {
    const title = getProblemTitle(problem).toLowerCase();
    if (!title) return false;
    return keywords.some((keyword) => title.includes(keyword));
}

function problemSemanticSeverity(problem: ProblemRow): Alert['severity'] {
    const criticalKeywords = [
        'zabbix agent is not available',
        'unavailable by icmp',
        'host is down',
        'link down',
        'interface down',
        'packet loss',
        'high icmp ping loss',
        'snmp unavailable',
        'unavailable by snmp',
    ];
    const warningKeywords = [
        'half-duplex',
        'high error rate',
        'response time',
        'latency',
        'restarted (uptime < 10m)',
    ];

    if (hasProblemKeyword(problem, criticalKeywords)) return 'critical';
    if (hasProblemKeyword(problem, warningKeywords)) return 'warning';

    return severityToAlertLevel(problem.severity);
}

function isIcmpOnlyReachabilityProblem(problem: ProblemRow): boolean {
    const title = getProblemTitle(problem).toLowerCase();
    if (!title) return false;
    return (
        title.includes('icmp')
        && (
            title.includes('unavailable')
            || title.includes('unreachable')
            || title.includes('loss')
            || title.includes('ping failed')
        )
    );
}

function mapRoleToEquipmentType(role: unknown, hostName: unknown): Equipment['type'] {
    const rawRole = String(role || '').toLowerCase();
    const rawHost = String(hostName || '').toLowerCase();

    if (rawRole.includes('router')) return 'router';
    if (rawRole.includes('switch')) return 'switch';
    if (rawRole.includes('server') || rawRole.includes('linux')) return 'server';
    if (rawRole.includes('pc') || rawRole.includes('client')) return 'access_point';
    if (rawHost.includes('fw') || rawHost.includes('firewall')) return 'firewall';
    if (rawHost.includes('ap') || rawHost.includes('wifi')) return 'access_point';
    return 'switch';
}

function mapEquipmentTypeToHostRole(type: Equipment['type']): string {
    switch (type) {
        case 'router':
            return 'router';
        case 'switch':
            return 'switch';
        case 'server':
            return 'server';
        case 'access_point':
            return 'pc';
        case 'firewall':
            return 'router';
        default:
            return 'unknown';
    }
}

function metricNameFromKey(key: string): MetricHistory['metric_name'] | null {
    const value = key.toLowerCase();
    if (value.includes('cpu')) return 'cpu';
    if (value.includes('memory') || value.includes('vm.memory')) return 'memory';
    if (value.includes('icmppingsec') || value.includes('latency')) return 'latency';
    if (value.includes('icmppingloss') || value.includes('packet') || value.includes('loss')) return 'packet_loss';
    if (value.startsWith('net.if.in[') || value.startsWith('net.if.out[') || value.includes('bits')) return 'bandwidth';
    return null;
}

function categoryFromMetricKey(key: string, metricFamily: unknown): EquipmentMetricCategory {
    const keyValue = String(key || '').toLowerCase();
    const family = String(metricFamily || '').toLowerCase();

    if (
        keyValue.includes('cpu')
        || keyValue.includes('vm.memory')
        || keyValue.includes('memory')
    ) {
        return 'cpu_memory';
    }

    if (
        keyValue.startsWith('net.if.status[')
        || keyValue.includes('adminstatus')
        || keyValue.includes('operstatus')
        || keyValue.startsWith('net.if.speed[')
        || keyValue.startsWith('net.if.type[')
    ) {
        return 'interfaces';
    }

    if (
        keyValue.includes('icmpping')
        || keyValue.startsWith('net.if.in[')
        || keyValue.startsWith('net.if.out[')
        || keyValue.includes('errors')
        || keyValue.includes('discards')
        || family.includes('ping')
        || family.includes('traffic')
        || family.includes('error')
    ) {
        return 'network';
    }

    if (
        keyValue.includes('sensor.')
        || keyValue.includes('system.hw')
        || keyValue.includes('system.descr')
        || keyValue.includes('system.objectid')
        || keyValue.includes('system.contact')
        || keyValue.includes('system.location')
        || keyValue.includes('fan')
        || keyValue.includes('temp')
        || keyValue.includes('psu')
    ) {
        return 'hardware';
    }

    if (
        keyValue.includes('vfs.fs')
        || keyValue.includes('storage')
        || keyValue.includes('disk')
    ) {
        return 'storage';
    }

    return 'other';
}

function normalizeMetricValue(metricName: MetricHistory['metric_name'], rawValue: number): number {
    if (!Number.isFinite(rawValue)) return 0;

    if (metricName === 'latency') {
        if (rawValue <= 0) return 0;
        if (rawValue <= 10) return Number((rawValue * 1000).toFixed(2));
        return Number(rawValue.toFixed(2));
    }

    if (metricName === 'bandwidth') {
        const normalized = Math.log10(Math.abs(rawValue) + 1) * 17.5;
        return clampPercent(normalized);
    }

    if (metricName === 'cpu' || metricName === 'memory' || metricName === 'packet_loss') {
        if (rawValue <= 100) return Number(rawValue.toFixed(2));
        return clampPercent(Math.log10(rawValue + 1) * 22);
    }

    return Number(rawValue.toFixed(2));
}

function detectActionType(message: string): MaintenanceRecommendation['action_type'] {
    const text = message.toLowerCase();
    if (text.includes('firmware') || text.includes('version')) return 'firmware_update';
    if (text.includes('latency') || text.includes('packet') || text.includes('loss')) return 'inspection';
    if (text.includes('cpu') || text.includes('memory')) return 'reconfiguration';
    if (text.includes('interface') || text.includes('port')) return 'replacement';
    return 'inspection';
}

function toNullableInt(value: unknown): number | null {
    const numeric = Number(value);
    if (!Number.isFinite(numeric)) return null;
    return Math.trunc(numeric);
}

function toNullableFloat(value: unknown): number | null {
    const numeric = Number(value);
    if (!Number.isFinite(numeric)) return null;
    return Number(numeric);
}

function extractNumericFromText(value: unknown): number | null {
    const text = String(value || '').trim();
    if (!text) return null;
    const match = text.match(/-?\d+(?:[.,]\d+)?/);
    if (!match) return null;
    const normalized = match[0].replace(',', '.');
    return toNullableFloat(normalized);
}

function normalizeDataState(value: unknown): 'fresh' | 'stale' | 'host_down' | 'unknown' {
    const text = String(value || '').trim().toLowerCase();
    if (text === 'fresh' || text === 'stale' || text === 'host_down') {
        return text;
    }
    return 'unknown';
}

function isHostDisabled(value: unknown): boolean {
    const numeric = Number(value);
    if (Number.isFinite(numeric)) {
        // Zabbix host.status: 0=enabled, 1=disabled
        return numeric === 1;
    }

    const text = String(value || '').toLowerCase();
    if (!text) return false;
    if (text.includes('disable')) return true;
    if (text.includes('enable')) return false;
    return false;
}

function hostAvailabilityState(host: HostRow): 'up' | 'down' | 'unknown' {
    const values = [host.snmp_available, host.agent_available, host.availability]
        .map(toNullableInt)
        .filter((value): value is number => value !== null);

    if (values.some((value) => value === 2)) return 'down';
    if (values.some((value) => value === 1)) return 'up';
    return 'unknown';
}

function linkTypeToConnectionType(linkType: unknown): NetworkConnection['connection_type'] {
    const value = String(linkType || '').toLowerCase();
    if (value.includes('fiber') || value.includes('fibre')) return 'fiber';
    if (value.includes('wireless') || value.includes('wifi')) return 'wireless';
    return 'ethernet';
}

function computeHostSignals(latestRows: HostLatestValuePoint[]) {
    const lowered = latestRows
        .map((row) => {
            const state = normalizeDataState(row.data_state);
            const raw = row.raw_value ?? row.last_known_raw_value ?? row.display_value ?? row.last_known_display_value;
            const numericCandidate =
                toNullableFloat(raw) ?? toNullableFloat(row.raw_value) ?? extractNumericFromText(raw);
            return {
                keyLower: String(row.key || '').toLowerCase(),
                numericValue: state === 'fresh' ? numericCandidate : null,
            };
        })
        .filter((row) => row.keyLower);

    const pick = (matcher: (key: string) => boolean): number | null => {
        const row = lowered.find((item) => matcher(item.keyLower) && item.numericValue !== null);
        return row ? row.numericValue : null;
    };

    const pickAll = (matcher: (key: string) => boolean): number[] =>
        lowered
            .filter((item) => matcher(item.keyLower) && item.numericValue !== null)
            .map((item) => item.numericValue as number);

    const cpuRaw = pick((key) =>
        key.includes('system.cpu.util')
        || key.includes('cpu.util')
        || key.includes('cpuusage'),
    );
    const memoryRaw = pick((key) =>
        key.includes('vm.memory.util')
        || key.includes('memory.utilization')
        || key.includes('memory.pused')
        || key.includes('vm.memory.pused'),
    );
    const latencyRaw = pick((key) => key.includes('icmppingsec') || key.includes('latency'));
    const packetLossRaw = pick((key) => key.includes('icmppingloss') || key.includes('packet') || key.includes('loss'));
    const uptimeRaw = pick((key) =>
        key.includes('system.uptime')
        || key.includes('system.net.uptime')
        || key.includes('system.hw.uptime'),
    );
    const bandwidthCandidates = pickAll((key) => key.startsWith('net.if.in[') || key.startsWith('net.if.out['));

    const bandwidthRaw =
        bandwidthCandidates.length > 0
            ? Math.max(...bandwidthCandidates.map((value) => Math.abs(value)))
            : null;

    return {
        cpu_usage: normalizeMetricValue('cpu', cpuRaw ?? 0),
        memory_usage: normalizeMetricValue('memory', memoryRaw ?? 0),
        latency: normalizeMetricValue('latency', latencyRaw ?? 0),
        packet_loss: normalizeMetricValue('packet_loss', packetLossRaw ?? 0),
        bandwidth_usage: normalizeMetricValue('bandwidth', bandwidthRaw ?? 0),
        uptime_hours: uptimeRaw && Number.isFinite(uptimeRaw) ? Math.max(0, Math.round(uptimeRaw / 3600)) : 0,
    };
}

async function fetchHostsRaw(): Promise<HostRow[]> {
    const cacheKey = 'hosts_raw';
    const cached = cacheGet<HostRow[]>(cacheKey);
    if (cached) return cached;

    const response = await requestJSON<BackendEnvelope<HostRow>>('/db/hosts');
    const rows = unwrapResults(response).map((row) => {
        const technical = String(row.host || row.name || '').trim();
        const aliased = aliasHostName(technical);
        return {
            ...row,
            host: aliased || row.host || row.name || null,
            name: aliased || row.name || row.host || null,
        };
    });
    cacheSet(cacheKey, rows);
    return rows;
}

async function fetchProblemsRaw(
    limit = 500,
    options: { dedup?: boolean; dedupWindowSeconds?: number } = {},
): Promise<ProblemRow[]> {
    const dedup = options.dedup !== undefined ? Boolean(options.dedup) : true;
    const dedupWindowSeconds = Math.max(60, Number(options.dedupWindowSeconds ?? 900) || 900);
    const cacheKey = `problems_raw_${limit}_${dedup ? 'dedup' : 'raw'}_${dedupWindowSeconds}`;
    const cached = cacheGet<ProblemRow[]>(cacheKey);
    if (cached) return cached;

    const params = new URLSearchParams({
        limit: String(limit),
        offset: '0',
        dedup: dedup ? 'true' : 'false',
    });
    if (dedup) {
        params.set('dedup_window_seconds', String(dedupWindowSeconds));
    }

    const response = await requestJSON<BackendEnvelope<ProblemRow>>(`/db/problems?${params.toString()}`);
    const rows = unwrapResults(response);
    cacheSet(cacheKey, rows);
    return rows;
}

async function fetchAlertsSummaryRaw(
    options: {
        hostId?: number | null;
        status?: string | null;
        dedupWindowSeconds?: number;
    } = {},
): Promise<AlertsSummary> {
    const hostId = options.hostId ?? null;
    const status = (options.status ?? 'PROBLEM') || 'PROBLEM';
    const dedupWindowSeconds = Math.max(60, Number(options.dedupWindowSeconds ?? 900) || 900);
    const cacheKey = `alerts_summary_${hostId ?? 'all'}_${status}_${dedupWindowSeconds}`;
    const cached = cacheGet<AlertsSummary>(cacheKey);
    if (cached) return cached;

    const params = new URLSearchParams({
        status: String(status),
        dedup_window_seconds: String(dedupWindowSeconds),
    });
    if (hostId !== null && Number.isFinite(Number(hostId))) {
        params.set('host_id', String(hostId));
    }

    const response = await requestJSON<BackendEnvelope<AlertsSummary>>(`/db/alerts/summary?${params.toString()}`);
    const payload = unwrapResult(response);
    const summary: AlertsSummary = {
        generated_at: String(payload?.generated_at || new Date().toISOString()),
        dedup_window_seconds: Number(payload?.dedup_window_seconds || dedupWindowSeconds),
        filters: {
            host_id: payload?.filters?.host_id ?? hostId,
            status: payload?.filters?.status ?? String(status),
        },
        totals: {
            alerts: Number(payload?.totals?.alerts || 0),
            critical: Number(payload?.totals?.critical || 0),
            warning: Number(payload?.totals?.warning || 0),
            info: Number(payload?.totals?.info || 0),
            occurrences: Number(payload?.totals?.occurrences || 0),
        },
        hosts: {
            affected: Number(payload?.hosts?.affected || 0),
        },
    };

    cacheSet(cacheKey, summary);
    return summary;
}

async function fetchHostHistoryRaw(hostId: number, limit = 120): Promise<HostHistoryPoint[]> {
    const cacheKey = `history_raw_${hostId}_${limit}`;
    const cached = cacheGet<HostHistoryPoint[]>(cacheKey);
    if (cached) return cached;

    const response = await requestJSON<BackendEnvelope<{ history: HostHistoryPoint[] }>>(
        `/db/hosts/${hostId}/history?limit=${limit}`,
    );
    const result = unwrapResult(response);
    const rows = result?.history || [];
    cacheSet(cacheKey, rows);
    return rows;
}

async function fetchHostLatestValuesRaw(hostId: number): Promise<HostLatestValuePoint[]> {
    const cacheKey = `latest_values_raw_${hostId}`;
    const cached = cacheGet<HostLatestValuePoint[]>(cacheKey);
    if (cached) return cached;

    const response = await requestJSON<BackendEnvelope<{ latest_values: HostLatestValuePoint[] }>>(
        `/db/hosts/${hostId}/latest-values`,
    );
    const result = unwrapResult(response);
    const rows = result?.latest_values || [];
    cacheSet(cacheKey, rows);
    return rows;
}

async function fetchHostItemsRaw(hostId: number): Promise<HostItemsPayload> {
    const cacheKey = `host_items_raw_${hostId}`;
    const cached = cacheGet<HostItemsPayload>(cacheKey);
    if (cached) return cached;

    const response = await requestJSON<BackendEnvelope<HostItemsPayload>>(`/db/hosts/${hostId}/items`);
    const payload = unwrapResult(response) || {};
    const host = payload.host || {};
    const technicalHost = String(host.host || host.name || '').trim();
    const aliasedHost = aliasHostName(technicalHost);
    const normalizedPayload: HostItemsPayload = {
        ...payload,
        host: {
            ...host,
            host: aliasedHost || host.host || host.name || null,
            name: aliasedHost || host.name || host.host || null,
        },
    };
    cacheSet(cacheKey, normalizedPayload);
    return normalizedPayload;
}

async function fetchHostMetricsBundle(hostId: number, historyLimit = 2000): Promise<HostMetricsBundle> {
    const cacheKey = `host_metrics_bundle_${hostId}_${historyLimit}`;
    const cached = cacheGet<HostMetricsBundle>(cacheKey);
    if (cached) return cached;

    const [itemsPayload, historyRows] = await Promise.all([
        fetchHostItemsRaw(hostId),
        fetchHostHistoryRaw(hostId, historyLimit),
    ]);

    const pointsByItemId = new Map<number, HostMetricPoint[]>();
    historyRows.forEach((row) => {
        const itemId = Number(row.item_id);
        const value = toNullableFloat(row.value);
        const clock = toEpoch(row.clock);
        if (!Number.isFinite(itemId) || clock <= 0) return;

        const current = pointsByItemId.get(itemId) || [];
        current.push({
            history_id: Number(row.history_id),
            clock,
            value,
            raw_value: row.raw_value ?? null,
            display_value: row.display_value ?? row.raw_value ?? null,
            value_type: toNullableInt(row.value_type),
            collected_at: row.collected_at || null,
        });
        pointsByItemId.set(itemId, current);
    });

    pointsByItemId.forEach((points) => {
        points.sort((a, b) => a.clock - b.clock);
    });

    const rows = itemsPayload.items || [];
    const items: HostMetricItem[] = rows.map((row) => {
        const itemId = Number(row.id);
        const points = Number.isFinite(itemId) ? (pointsByItemId.get(itemId) || []) : [];
        const latestPoint = points.length > 0 ? points[points.length - 1] : null;
        const dataState = normalizeDataState(row.data_state);
        const latestRawValue = row.latest_raw_value ?? null;
        const latestDisplayValue = row.latest_display_value ?? latestRawValue;
        const lastKnownDisplayValue =
            row.last_known_display_value
            ?? row.last_known_raw_value
            ?? latestDisplayValue
            ?? null;
        const latestNumericValue =
            dataState === 'fresh'
                ? (
                    toNullableFloat(row.latest_numeric_value)
                    ?? toNullableFloat(latestRawValue)
                    ?? extractNumericFromText(latestDisplayValue)
                )
                : null;

        return {
            item_id: itemId,
            zabbix_item_id: String(row.zabbix_item_id || ''),
            key: String(row.key || ''),
            name: String(row.name || row.key || `item-${row.id}`),
            category: categoryFromMetricKey(String(row.key || ''), row.metric_family),
            interface_name: row.interface_name ? String(row.interface_name) : null,
            metric_family: row.metric_family ? String(row.metric_family) : null,
            value_type: Number(row.value_type ?? 0),
            latest_value: latestNumericValue,
            latest_raw_value: latestRawValue,
            latest_display_value: latestDisplayValue,
            last_known_display_value: lastKnownDisplayValue,
            data_state: dataState,
            is_stale: Boolean(row.is_stale),
            host_down: Boolean(row.host_down),
            latest_clock: toEpoch(row.latest_metric_clock) || (latestPoint ? Number(latestPoint.clock) : null),
            points,
        };
    });

    items.sort((a, b) => {
        if (a.category !== b.category) return a.category.localeCompare(b.category);
        return a.name.localeCompare(b.name);
    });

    const hostName = String(itemsPayload.host?.name || itemsPayload.host?.host || `host-${hostId}`);
    const bundle: HostMetricsBundle = {
        host_id: hostId,
        host_name: hostName,
        items,
    };

    cacheSet(cacheKey, bundle);
    return bundle;
}

async function queryEquipment(args: QueryArgs = {}): Promise<ListResponse<Equipment>> {
    const hosts = await fetchHostsRaw();
    const problems = await fetchProblemsRaw(500, { dedup: true });

    const maxItems = args.limit ?? hosts.length;
    const selectedHosts = hosts.slice(0, maxItems);

    const problemsByHost = new Map<number, ProblemRow[]>();
    problems.forEach((problem) => {
        const hostId = Number(problem.host_id);
        const current = problemsByHost.get(hostId) || [];
        current.push(problem);
        problemsByHost.set(hostId, current);
    });

    const latestValuesByHost = await Promise.all(
        selectedHosts.map((host) => fetchHostLatestValuesRaw(Number(host.id)).catch(() => [])),
    );

    const nowSec = Math.floor(Date.now() / 1000);
    const items: Equipment[] = selectedHosts.map((host, index) => {
        const hostId = Number(host.id);
        const hostProblems = problemsByHost.get(hostId) || [];
        const activeProblems = hostProblems.filter(
            (problem) => String(problem.status).toUpperCase() === 'PROBLEM',
        );
        const hasHardCritical = activeProblems.some(
            (problem) => problemSemanticSeverity(problem) === 'critical',
        );
        const hasWarningLevel = activeProblems.some(
            (problem) => problemSemanticSeverity(problem) === 'warning',
        );
        const signals = computeHostSignals(latestValuesByHost[index] || []);
        const latestClock = Number(host.latest_metric_clock || 0);
        const stale = !latestClock || nowSec - latestClock > 15 * 60;
        const disabled = isHostDisabled(host.status);
        const availability = hostAvailabilityState(host);

        let status: Equipment['status'] = 'online';
        if (disabled || availability === 'down' || (stale && availability !== 'up')) {
            status = 'offline';
        } else if (hasHardCritical) {
            status = 'critical';
        } else if (hasWarningLevel) {
            status = 'warning';
        } else if (stale) {
            status = 'offline';
        }

        return {
            id: hostId,
            name: String(host.name || host.host || `host-${hostId}`),
            type: mapRoleToEquipmentType(host.role, host.name || host.host),
            ip_address: String(host.ip_address || host.dns || 'N/A'),
            location: String(host.location || 'N/A'),
            status,
            health_score: 0,
            risk_score: 0,
            cpu_usage: signals.cpu_usage,
            memory_usage: signals.memory_usage,
            bandwidth_usage: signals.bandwidth_usage,
            latency: signals.latency,
            packet_loss: signals.packet_loss,
            uptime_hours: signals.uptime_hours,
            firmware_version: 'N/A',
            last_maintenance: host.last_seen_at ? host.last_seen_at.split('T')[0] : new Date().toISOString().split('T')[0],
            created_at: host.last_seen_at || new Date().toISOString(),
        };
    });

    return { data: { items } };
}

async function createEquipment(args: CreateArgs<EquipmentCreateInput>): Promise<ItemResponse<Equipment>> {
    const data = args.data;
    const role: HostRole = data.role || (mapEquipmentTypeToHostRole(data.type) as HostRole);

    const roleDefaults: Record<HostRole, { group: string; template: string; monitor: string }> = {
        switch: { group: 'Network/Switchers', template: 'Cisco IOS by SNMP', monitor: 'snmp' },
        router: { group: 'Network/Routers', template: 'Cisco IOS by SNMP', monitor: 'snmp' },
        server: { group: 'Servers/Linux', template: 'Linux by Zabbix agent', monitor: 'agent' },
        pc: { group: 'Clients/PCs', template: 'Linux by Zabbix agent', monitor: 'agent' },
    };

    const defaults = roleDefaults[role];
    const monitorVia: MonitorVia = data.monitor_via || (defaults.monitor as MonitorVia);
    const effectivePort = String(
        data.port || (monitorVia === 'agent' ? '10050' : '161'),
    );
    const technicalHost = String(data.host || data.name || '').trim() || String(data.name || '').trim();
    const displayName = String(data.name || technicalHost).trim() || technicalHost;

    const response = await requestJSON<BackendEnvelope<any>>('/zabbix/hosts/create', {
        method: 'POST',
        body: JSON.stringify({
            name: displayName,
            host: technicalHost,
            ip_address: data.ip_address,
            dns: String(data.dns || '').trim(),
            port: effectivePort,
            role,
            monitor_via: monitorVia,
            group_name: String(data.group_name || defaults.group),
            template_name: String(data.template_name || defaults.template),
            snmp_community: data.snmp_community || undefined,
            location: String(data.location || '').trim() || undefined,
            sync_after_create: true,
        }),
    });

    const createdResult = unwrapResult(response);
    const zabbixHostId = createdResult?.zabbix_host_id ? String(createdResult.zabbix_host_id) : null;

    const equipmentList = (await queryEquipment({ limit: 500 })).data.items;
    const fallbackCreated: Equipment = {
        id: Date.now(),
        name: data.name,
        type: data.type,
        ip_address: data.ip_address,
        location: data.location ?? 'N/A',
        status: data.status ?? 'online',
        health_score: 100,
        risk_score: 0,
        cpu_usage: 0,
        memory_usage: 0,
        bandwidth_usage: 0,
        latency: 0,
        packet_loss: 0,
        uptime_hours: 0,
        firmware_version: 'N/A',
        last_maintenance: new Date().toISOString().split('T')[0],
        created_at: new Date().toISOString(),
    };

    const created =
        equipmentList.find((item) => zabbixHostId && String(item.id) === zabbixHostId) ||
        equipmentList.find((item) => item.name.toLowerCase() === data.name.toLowerCase()) ||
        fallbackCreated;

    return { data: created };
}

async function deleteEquipment(args: DeleteArgs): Promise<{ data: { deleted: boolean } }> {
    const localHostId = Number(args.id);
    if (!Number.isFinite(localHostId) || localHostId <= 0) {
        throw new Error('Invalid host id');
    }

    await requestJSON<BackendEnvelope<any>>('/zabbix/hosts/delete', {
        method: 'POST',
        body: JSON.stringify({
            local_host_id: localHostId,
            sync_after_delete: true,
        }),
    });

    return { data: { deleted: true } };
}

async function getEquipmentCreateOptions(): Promise<ItemResponse<HostCreateOptionsPayload>> {
    const response = await requestJSON<BackendEnvelope<HostCreateOptionsPayload>>(
        '/zabbix/hosts/create-options',
    );
    return { data: unwrapResult(response) || {} };
}

async function queryTopologyConnections(args: QueryArgs = {}): Promise<ListResponse<NetworkConnection>> {
    const limit = args.limit ?? 500;
    const response = await requestJSON<BackendEnvelope<TopologyLinkRow>>(
        '/db/topology-links?active_only=false&limit=2000&offset=0',
    );
    const backendLinks = unwrapResults(response)
        .filter((row) => Number.isFinite(Number(row.src_host_id)) && Number.isFinite(Number(row.dst_host_id)))
        .map((row) => ({
            id: Number(row.id),
            source_equipment_id: Number(row.src_host_id),
            target_equipment_id: Number(row.dst_host_id),
            connection_type: linkTypeToConnectionType(row.link_type),
            bandwidth_capacity: String(row.link_type || 'N/A'),
            status: row.is_active ? 'active' : 'down',
        } as NetworkConnection));

    const localLinks = readStorage<NetworkConnection[]>(STORAGE_KEYS.localConnections, []);
    const hiddenIds = new Set<number>(readStorage<number[]>(STORAGE_KEYS.hiddenConnectionIds, []));
    const overrides = readStorage<Record<string, Partial<NetworkConnection>>>(STORAGE_KEYS.connectionOverrides, {});

    const merged = [...backendLinks, ...localLinks]
        .filter((item) => !hiddenIds.has(item.id))
        .map((item) => ({
            ...item,
            ...(overrides[String(item.id)] || {}),
        }));

    const canonicalConnectionKey = (item: NetworkConnection) => {
        const left = Math.min(item.source_equipment_id, item.target_equipment_id);
        const right = Math.max(item.source_equipment_id, item.target_equipment_id);
        return `${left}:${right}:${item.connection_type}`;
    };

    const scoreConnection = (item: NetworkConnection): number => {
        if (item.status === 'active') return 3;
        if (item.status === 'degraded') return 2;
        return 1;
    };

    const dedupedByPair = new Map<string, NetworkConnection>();
    merged.forEach((item) => {
        const key = canonicalConnectionKey(item);
        const existing = dedupedByPair.get(key);
        if (!existing) {
            dedupedByPair.set(key, item);
            return;
        }

        const existingScore = scoreConnection(existing);
        const nextScore = scoreConnection(item);
        if (nextScore > existingScore) {
            dedupedByPair.set(key, item);
        }
    });

    const deduped = Array.from(dedupedByPair.values()).slice(0, limit);

    return { data: { items: deduped } };
}

async function createTopologyConnection(args: CreateArgs<NetworkConnectionCreateInput>): Promise<ItemResponse<NetworkConnection>> {
    const current = readStorage<NetworkConnection[]>(STORAGE_KEYS.localConnections, []);
    const id = Date.now();
    const created: NetworkConnection = {
        id,
        source_equipment_id: Number(args.data.source_equipment_id),
        target_equipment_id: Number(args.data.target_equipment_id),
        connection_type: args.data.connection_type || 'ethernet',
        bandwidth_capacity: args.data.bandwidth_capacity || '1Gbps',
        status: args.data.status || 'active',
    };
    writeStorage(STORAGE_KEYS.localConnections, [...current, created]);
    return { data: created };
}

async function updateTopologyConnection(args: UpdateArgs<NetworkConnection>): Promise<ItemResponse<NetworkConnection>> {
    const id = Number(args.id);
    const localLinks = readStorage<NetworkConnection[]>(STORAGE_KEYS.localConnections, []);
    const localIndex = localLinks.findIndex((item) => item.id === id);

    if (localIndex >= 0) {
        const updated = { ...localLinks[localIndex], ...args.data };
        localLinks[localIndex] = updated;
        writeStorage(STORAGE_KEYS.localConnections, localLinks);
        return { data: updated };
    }

    const overrides = readStorage<Record<string, Partial<NetworkConnection>>>(STORAGE_KEYS.connectionOverrides, {});
    overrides[String(id)] = { ...(overrides[String(id)] || {}), ...args.data };
    writeStorage(STORAGE_KEYS.connectionOverrides, overrides);

    const current = (await queryTopologyConnections({ limit: 2000 })).data.items.find((item) => item.id === id);
    return {
        data: {
            ...(current || {
                id,
                source_equipment_id: 0,
                target_equipment_id: 0,
                connection_type: 'ethernet',
                bandwidth_capacity: 'N/A',
                status: 'active',
            }),
            ...args.data,
        } as NetworkConnection,
    };
}

async function deleteTopologyConnection(args: DeleteArgs): Promise<{ data: { deleted: boolean } }> {
    const id = Number(args.id);
    const localLinks = readStorage<NetworkConnection[]>(STORAGE_KEYS.localConnections, []);
    const filteredLocal = localLinks.filter((item) => item.id !== id);

    if (filteredLocal.length !== localLinks.length) {
        writeStorage(STORAGE_KEYS.localConnections, filteredLocal);
        return { data: { deleted: true } };
    }

    const hiddenIds = readStorage<number[]>(STORAGE_KEYS.hiddenConnectionIds, []);
    if (!hiddenIds.includes(id)) hiddenIds.push(id);
    writeStorage(STORAGE_KEYS.hiddenConnectionIds, hiddenIds);
    return { data: { deleted: true } };
}

async function queryAlerts(args: QueryArgs = {}): Promise<ListResponse<Alert>> {
    const limit = Math.max(1, args.limit ?? 100);
    const offset = Math.max(0, args.offset ?? 0);
    const severityFilter = String(args.query?.severity || 'all').toLowerCase();
    const typeFilter = String(args.query?.type || 'all').toLowerCase();
    const searchFilter = String(args.query?.search || '').trim().toLowerCase();
    const showResolved = Boolean(args.query?.show_resolved);
    const fetchLimit = Math.max(limit + offset + 80, 120);
    const problems = await fetchProblemsRaw(fetchLimit, { dedup: true });
    const resolvedIds = new Set<number>(readStorage<number[]>(STORAGE_KEYS.resolvedAlerts, []));
    const ignoredIds = new Set<number>(readStorage<number[]>(STORAGE_KEYS.ignoredAlerts, []));
    const deletedIds = new Set<number>(readStorage<number[]>(STORAGE_KEYS.deletedAlerts, []));

    type GroupedAlert = {
        signature: string;
        alertId: number;
        equipmentId: number;
        message: string;
        metricName: string;
        thresholdValue: number;
        latestClock: number;
        latestProblemClockRaw: unknown;
        latestResolvedClockRaw: unknown;
        severityRank: number;
        occurrenceCount: number;
        hasOpenProblem: boolean;
    };

    const severityRankFromLevel = (severity: Alert['severity']): number => {
        if (severity === 'critical') return 4;
        if (severity === 'warning') return 2;
        return 1;
    };

    const groupedBySignature = new Map<string, GroupedAlert>();
    problems
        .forEach((problem) => {
            const equipmentId = Number(problem.host_id);
            const message = getProblemTitle(problem) || 'Zabbix problem';
            const normalizedMessage = normalizeRecommendationMessage(message);
            const severityLevel = problemSemanticSeverity(problem);
            const severityRank = severityRankFromLevel(severityLevel);
            const metricName = 'problem';
            const thresholdValue = 0;
            const signature = `${equipmentId}|${severityLevel}|anomaly|${normalizedMessage}`;
            const alertId = stableHashId(`alert:${signature}`);
            if (deletedIds.has(alertId)) return;
            const problemClockRaw = problem.problem_clock;
            const problemClock = toEpoch(problemClockRaw);
            const problemOccurrences = Math.max(1, Number(problem.occurrence_count || 1));
            const isOpen = String(problem.status || '').toUpperCase() === 'PROBLEM';

            const existing = groupedBySignature.get(signature);
            if (!existing) {
                groupedBySignature.set(signature, {
                    signature,
                    alertId,
                    equipmentId,
                    message,
                    metricName,
                    thresholdValue,
                    latestClock: problemClock,
                    latestProblemClockRaw: problemClockRaw,
                    latestResolvedClockRaw: problem.resolved_clock,
                    severityRank,
                    occurrenceCount: problemOccurrences,
                    hasOpenProblem: isOpen,
                });
                return;
            }

            existing.occurrenceCount += problemOccurrences;
            if (problemClock >= existing.latestClock) {
                existing.latestClock = problemClock;
                existing.latestProblemClockRaw = problemClockRaw;
                existing.latestResolvedClockRaw = problem.resolved_clock;
                existing.message = message;
            }
            existing.severityRank = Math.max(existing.severityRank, severityRank);
            existing.hasOpenProblem = existing.hasOpenProblem || isOpen;
        });

    const mapped: Alert[] = Array.from(groupedBySignature.values()).map((group) => {
        const severity: Alert['severity'] =
            group.severityRank >= 4
                ? 'critical'
                : group.severityRank >= 2
                    ? 'warning'
                    : 'info';
        const baseResolved = !group.hasOpenProblem;
        const isResolved = baseResolved || resolvedIds.has(group.alertId);
        const isIgnored = ignoredIds.has(group.alertId);

        return {
            id: group.alertId,
            equipment_id: group.equipmentId,
            severity,
            type: 'anomaly',
            message: group.message,
            metric_name: group.metricName,
            metric_value: group.severityRank * 20,
            threshold_value: group.thresholdValue,
            is_resolved: isResolved,
            resolved_at: isResolved ? toISO(group.latestResolvedClockRaw || Date.now()) : null,
            is_ignored: isIgnored,
            ignored_at: isIgnored ? toISO(Date.now()) : null,
            created_at: toISO(group.latestProblemClockRaw),
            occurrence_count: group.occurrenceCount,
        };
    });

    const sorted = [...mapped].sort((a, b) => {
        const delta = new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
        return args.sort && args.sort.startsWith('-') ? delta : -delta;
    });

    const filtered = sorted.filter((alert) => {
        if (!showResolved && (alert.is_resolved || alert.is_ignored)) {
            return false;
        }
        if (severityFilter !== 'all' && alert.severity !== severityFilter) {
            return false;
        }
        if (typeFilter !== 'all' && alert.type !== typeFilter) {
            return false;
        }
        if (searchFilter) {
            const message = String(alert.message || '').toLowerCase();
            if (!message.includes(searchFilter)) {
                return false;
            }
        }
        return true;
    });

    return { data: { items: filtered.slice(offset, offset + limit) } };
}

async function updateAlert(args: UpdateArgs<Alert>): Promise<ItemResponse<Alert>> {
    const alertId = Number(args.id);
    const resolvedIds = readStorage<number[]>(STORAGE_KEYS.resolvedAlerts, []);
    const ignoredIds = readStorage<number[]>(STORAGE_KEYS.ignoredAlerts, []);
    const shouldResolve = Boolean(args.data.is_resolved);

    if (shouldResolve && !resolvedIds.includes(alertId)) {
        resolvedIds.push(alertId);
        writeStorage(STORAGE_KEYS.resolvedAlerts, resolvedIds);
    }
    if (!shouldResolve && resolvedIds.includes(alertId)) {
        writeStorage(
            STORAGE_KEYS.resolvedAlerts,
            resolvedIds.filter((value) => value !== alertId),
        );
    }
    if (ignoredIds.includes(alertId)) {
        writeStorage(
            STORAGE_KEYS.ignoredAlerts,
            ignoredIds.filter((value) => value !== alertId),
        );
    }

    return {
        data: {
            id: alertId,
            equipment_id: Number(args.data.equipment_id || 0),
            severity: (args.data.severity as Alert['severity']) || 'info',
            type: (args.data.type as Alert['type']) || 'anomaly',
            message: String(args.data.message || 'Alert updated'),
            metric_name: String(args.data.metric_name || 'problem'),
            metric_value: Number(args.data.metric_value || 0),
            threshold_value: Number(args.data.threshold_value || 0),
            is_resolved: shouldResolve,
            resolved_at: shouldResolve ? new Date().toISOString() : null,
            is_ignored: false,
            ignored_at: null,
            created_at: toISO(args.data.created_at || Date.now()),
        },
    };
}

async function ignoreAlert(args: DeleteArgs): Promise<ItemResponse<Alert>> {
    const alertId = Number(args.id);
    const ignoredIds = readStorage<number[]>(STORAGE_KEYS.ignoredAlerts, []);
    if (!ignoredIds.includes(alertId)) {
        ignoredIds.push(alertId);
        writeStorage(STORAGE_KEYS.ignoredAlerts, ignoredIds);
    }

    const resolvedIds = readStorage<number[]>(STORAGE_KEYS.resolvedAlerts, []);
    if (resolvedIds.includes(alertId)) {
        writeStorage(
            STORAGE_KEYS.resolvedAlerts,
            resolvedIds.filter((value) => value !== alertId),
        );
    }

    return {
        data: {
            id: alertId,
            equipment_id: 0,
            severity: 'info',
            type: 'anomaly',
            message: 'Alert ignored',
            metric_name: 'problem',
            metric_value: 0,
            threshold_value: 0,
            is_resolved: false,
            resolved_at: null,
            is_ignored: true,
            ignored_at: new Date().toISOString(),
            created_at: new Date().toISOString(),
        },
    };
}

async function deleteAlert(args: DeleteArgs): Promise<{ data: { deleted: boolean } }> {
    const alertId = Number(args.id);

    const deletedIds = readStorage<number[]>(STORAGE_KEYS.deletedAlerts, []);
    if (!deletedIds.includes(alertId)) {
        deletedIds.push(alertId);
        writeStorage(STORAGE_KEYS.deletedAlerts, deletedIds);
    }

    const resolvedIds = readStorage<number[]>(STORAGE_KEYS.resolvedAlerts, []);
    if (resolvedIds.includes(alertId)) {
        writeStorage(
            STORAGE_KEYS.resolvedAlerts,
            resolvedIds.filter((value) => value !== alertId),
        );
    }

    const ignoredIds = readStorage<number[]>(STORAGE_KEYS.ignoredAlerts, []);
    if (ignoredIds.includes(alertId)) {
        writeStorage(
            STORAGE_KEYS.ignoredAlerts,
            ignoredIds.filter((value) => value !== alertId),
        );
    }

    return { data: { deleted: true } };
}

function stableHashId(value: string): number {
    let hash = 2166136261;
    for (let i = 0; i < value.length; i += 1) {
        hash ^= value.charCodeAt(i);
        hash = Math.imul(hash, 16777619);
    }
    const normalized = hash >>> 0;
    return normalized === 0 ? 1 : normalized;
}

function normalizeRecommendationMessage(message: string): string {
    return message
        .toLowerCase()
        .replace(
            /\b(?:et|eth|gi|fa|te|ge|xe|se|po|port-channel|vlan|vl|lo|ens|eno|enp|bond)\d+(?:\/\d+)*(?:\.\d+)?(?:\([^)]+\))?\b/g,
            '<iface>',
        )
        .replace(/\bto_[a-z0-9_-]+\b/g, '<peer>')
        .replace(/\s+/g, ' ')
        .trim();
}

function normalizeRecommendationStatusEntry(
    value: unknown,
): RecommendationStatusEntry | null {
    if (typeof value === 'string') {
        return {
            status: value as MaintenanceRecommendation['status'],
            updated_at: null,
            last_alert_created_at: null,
            occurrence_count: 0,
        };
    }

    if (!value || typeof value !== 'object') {
        return null;
    }

    const row = value as Record<string, unknown>;
    const status = String(row.status || '').trim() as MaintenanceRecommendation['status'];
    if (!status) {
        return null;
    }

    return {
        status,
        updated_at: row.updated_at ? String(row.updated_at) : null,
        last_alert_created_at: row.last_alert_created_at
            ? String(row.last_alert_created_at)
            : null,
        occurrence_count: Math.max(0, Number(row.occurrence_count || 0)),
    };
}

function readRecommendationStatusStore(): RecommendationStatusStore {
    return readStorage<RecommendationStatusStore>(STORAGE_KEYS.recommendationStatus, {});
}

function resolveRecommendationStatusEntry(
    store: RecommendationStatusStore,
    ...keys: Array<string | number | null | undefined>
): RecommendationStatusEntry | null {
    for (const key of keys) {
        if (key === null || key === undefined) continue;
        const entry = normalizeRecommendationStatusEntry(store[String(key)]);
        if (entry) return entry;
    }
    return null;
}

async function queryMaintenanceRecommendations(
    args: QueryArgs = {},
): Promise<ListResponse<MaintenanceRecommendation>> {
    const limit = Math.max(1, args.limit ?? 100);
    const offset = Math.max(0, args.offset ?? 0);
    const statusFilter = String(args.query?.status || 'all').toLowerCase();
    const priorityFilter = String(args.query?.priority || 'all').toLowerCase();
    const fetchLimit = Math.max(limit + offset + 30, 120);
    const alerts = (await queryAlerts({ limit: fetchLimit, offset: 0, sort: '-created_at' })).data.items;
    const statusStore = readRecommendationStatusStore();

    const grouped = new Map<string, { signature: string; latest: Alert; count: number }>();
    alerts
        .filter((alert) => !alert.is_resolved)
        .forEach((alert) => {
            const actionType = detectActionType(alert.message);
            const normalizedMessage = normalizeRecommendationMessage(alert.message);
            const signature = `${alert.equipment_id}|${actionType}|${normalizedMessage}`;
            const existing = grouped.get(signature);
            const alertOccurrences = Math.max(1, Number(alert.occurrence_count || 1));
            if (!existing) {
                grouped.set(signature, { signature, latest: alert, count: alertOccurrences });
                return;
            }

            existing.count += alertOccurrences;
            if (new Date(alert.created_at).getTime() > new Date(existing.latest.created_at).getTime()) {
                existing.latest = alert;
            }
        });

    const items = Array.from(grouped.values()).map((group) => {
        const alert = group.latest;
        const recommendationId = stableHashId(`rec:${group.signature}`);
        const statusEntry = resolveRecommendationStatusEntry(
            statusStore,
            recommendationId,
            alert.id,
        );
        const statusFromStore = statusEntry?.status || 'pending';
        const latestAlertTimestamp = new Date(alert.created_at).getTime();
        const storedAlertTimestamp = statusEntry?.last_alert_created_at
            ? new Date(statusEntry.last_alert_created_at).getTime()
            : 0;
        const latestOccurrences = Math.max(1, Number(group.count || 1));
        const storedOccurrences = Math.max(0, Number(statusEntry?.occurrence_count || 0));
        const hasNewOccurrence =
            statusFromStore !== 'pending'
            && (
                (Number.isFinite(latestAlertTimestamp) && latestAlertTimestamp > storedAlertTimestamp)
                || latestOccurrences > storedOccurrences
            );
        const status: MaintenanceRecommendation['status'] = hasNewOccurrence
            ? 'pending'
            : statusFromStore;
        const priority: MaintenanceRecommendation['priority'] =
            alert.severity === 'critical'
                ? 'high'
                : alert.severity === 'warning'
                    ? 'medium'
                    : 'low';
        const actionType = detectActionType(alert.message);
        const estimatedDowntime =
            priority === 'high' ? '45 min' : priority === 'medium' ? '20 min' : '10 min';

        return {
            id: recommendationId,
            equipment_id: alert.equipment_id,
            priority,
            action_type: actionType,
            description: `Action recommandee: ${alert.message}`,
            reason: `Evenement detecte (${alert.type}) sur equipement ${alert.equipment_id}`,
            estimated_downtime: estimatedDowntime,
            status,
            validated_by:
                status === 'pending'
                    ? null
                    : status === 'automated'
                        ? 'system'
                        : 'admin@echo-line.local',
            validated_at: status === 'pending' ? null : new Date().toISOString(),
            created_at: alert.created_at,
            occurrence_count: group.count,
        } as MaintenanceRecommendation;
    });

    items.sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());

    const filtered = items.filter((item) => {
        if (statusFilter !== 'all' && item.status !== statusFilter) {
            return false;
        }
        if (priorityFilter !== 'all' && item.priority !== priorityFilter) {
            return false;
        }
        return true;
    });

    return { data: { items: filtered.slice(offset, offset + limit) } };
}

async function getAlertsSummary(): Promise<ItemResponse<AlertsSummary>> {
    const summary = await fetchAlertsSummaryRaw({
        status: 'PROBLEM',
        dedupWindowSeconds: 900,
    });
    return { data: summary };
}

async function updateMaintenanceRecommendation(
    args: UpdateArgs<MaintenanceRecommendation>,
): Promise<ItemResponse<MaintenanceRecommendation>> {
    const statusStore = readRecommendationStatusStore();
    const previous = resolveRecommendationStatusEntry(statusStore, args.id);
    const nextStatus = (args.data.status as MaintenanceRecommendation['status']) || 'pending';
    const occurrenceCount = Math.max(
        0,
        Number(args.data.occurrence_count ?? previous?.occurrence_count ?? 0),
    );
    const alertCreatedAt = args.data.created_at
        ? String(args.data.created_at)
        : String(previous?.last_alert_created_at || '');
    statusStore[String(args.id)] = {
        status: nextStatus,
        updated_at: new Date().toISOString(),
        last_alert_created_at: alertCreatedAt || null,
        occurrence_count: occurrenceCount,
    };
    writeStorage(STORAGE_KEYS.recommendationStatus, statusStore);

    return {
        data: {
            id: Number(args.id),
            equipment_id: Number(args.data.equipment_id || 0),
            priority: (args.data.priority as MaintenanceRecommendation['priority']) || 'medium',
            action_type:
                (args.data.action_type as MaintenanceRecommendation['action_type']) || 'inspection',
            description: String(args.data.description || 'Recommendation updated'),
            reason: String(args.data.reason || 'Manual update'),
            estimated_downtime: String(args.data.estimated_downtime || 'N/A'),
            status: nextStatus,
            validated_by:
                nextStatus === 'pending'
                    ? null
                    : nextStatus === 'automated'
                        ? 'system'
                        : 'admin@echo-line.local',
            validated_at: nextStatus === 'pending' ? null : new Date().toISOString(),
            created_at: toISO(args.data.created_at || Date.now()),
        },
    };
}

async function queryMetricHistory(args: QueryArgs = {}): Promise<ListResponse<MetricHistory>> {
    const limit = args.limit ?? 500;
    const hosts = await fetchHostsRaw();
    if (hosts.length === 0) {
        return { data: { items: [] } };
    }

    const perHostLimit = Math.max(60, Math.ceil(limit / hosts.length) + 40);
    const histories = await Promise.all(
        hosts.map((host) => fetchHostHistoryRaw(Number(host.id), perHostLimit).catch(() => [])),
    );

    const rows: MetricHistory[] = [];
    hosts.forEach((host, index) => {
        const hostId = Number(host.id);
        const historyRows = histories[index] || [];
        historyRows.forEach((row) => {
            const metricName = metricNameFromKey(String(row.key || ''));
            if (!metricName) return;
            const numericValue = toNullableFloat(row.value ?? row.raw_value);
            if (numericValue === null) return;

            rows.push({
                id: Number(row.history_id),
                equipment_id: hostId,
                metric_name: metricName,
                value: normalizeMetricValue(metricName, numericValue),
                recorded_at: toISO(row.clock),
            });
        });
    });

    rows.sort((a, b) => new Date(a.recorded_at).getTime() - new Date(b.recorded_at).getTime());
    if (args.sort && args.sort.startsWith('-')) rows.reverse();

    return { data: { items: rows.slice(0, limit) } };
}

async function runIngestionNow(): Promise<{ status?: string; message?: string }> {
    const response = await requestJSON<{ status?: string; message?: string }>('/ingestion/run', {
        method: 'POST',
    });
    cache.clear();
    emitAutoRefreshEvent();
    return response;
}

async function getIngestionStatus(): Promise<unknown> {
    return requestJSON('/ingestion/status');
}

async function getAIPredictions(): Promise<AIPredictionsResponse> {
    const payload = await requestJSON<AIPredictionsResponse>('/ai-test/predictions');
    const normalizedResults = (payload.results || []).map((row) => {
        const host = row.host || {};
        const hostName = aliasHostName(host.host || '');
        const fault = row.final_decision?.fault || {};
        const suspectedPeer = aliasHostName(fault.suspected_peer_host || '');
        return {
            ...row,
            host: {
                ...host,
                host: hostName || host.host || null,
            },
            final_decision: row.final_decision
                ? {
                    ...row.final_decision,
                    fault: {
                        ...fault,
                        suspected_peer_host: suspectedPeer || fault.suspected_peer_host || null,
                    },
                }
                : row.final_decision,
        };
    });

    return {
        ...payload,
        results: normalizedResults,
    };
}

async function getAnsibleHealth(): Promise<AnsibleHealthResult> {
    const response = await requestJSON<BackendEnvelope<AnsibleHealthResult>>('/maintenance/ansible-health');
    return unwrapResult(response) || {};
}

async function repairInterfaceViaAnsible(args: {
    target_host: string;
    interface_name: string;
}): Promise<AnsibleRepairResult> {
    const targetHost = canonicalTechnicalHostName(args.target_host);
    const interfaceName = String(args.interface_name || '').trim();

    if (!targetHost) {
        throw new Error('target_host is required');
    }
    if (!interfaceName) {
        throw new Error('interface_name is required');
    }

    const response = await requestJSON<BackendEnvelope<AnsibleRepairResult>>(
        '/maintenance/repair-interface',
        {
            method: 'POST',
            body: JSON.stringify({
                target_host: targetHost,
                interface_name: interfaceName,
            }),
        },
    );
    return unwrapResult(response) || {};
}

async function getAutoRemediationSettings(): Promise<AutoRemediationSettings> {
    const response = await requestJSON<BackendEnvelope<AutoRemediationSettings>>('/maintenance/auto-remediation/settings');
    return unwrapResult(response) || {};
}

async function getAutoRemediationPlan(args?: {
    include_risk_before_problem?: boolean;
    min_confidence?: number;
}): Promise<AutoRemediationPlan> {
    const query = new URLSearchParams();
    if (typeof args?.include_risk_before_problem === 'boolean') {
        query.set('include_risk_before_problem', args.include_risk_before_problem ? 'true' : 'false');
    }
    if (typeof args?.min_confidence === 'number' && Number.isFinite(args.min_confidence)) {
        query.set('min_confidence', String(args.min_confidence));
    }

    const suffix = query.toString() ? `?${query.toString()}` : '';
    const response = await requestJSON<BackendEnvelope<AutoRemediationPlan>>(
        `/maintenance/auto-remediation/plan${suffix}`,
    );
    return unwrapResult(response) || {};
}

async function runAutoRemediation(args?: {
    execute?: boolean;
    include_risk_before_problem?: boolean;
    min_confidence?: number;
    max_actions?: number;
}): Promise<AutoRemediationRunResult> {
    const response = await requestJSON<BackendEnvelope<AutoRemediationRunResult>>(
        '/maintenance/auto-remediation/run',
        {
            method: 'POST',
            body: JSON.stringify({
                execute: Boolean(args?.execute),
                include_risk_before_problem: args?.include_risk_before_problem,
                min_confidence: args?.min_confidence,
                max_actions: args?.max_actions,
            }),
        },
    );
    return unwrapResult(response) || {};
}

async function getAutoRemediationHistory(limit = 50): Promise<Array<Record<string, unknown>>> {
    const safeLimit = Math.max(1, Math.min(500, Number(limit) || 50));
    const response = await requestJSON<BackendEnvelope<Record<string, unknown>>>(
        `/maintenance/auto-remediation/history?limit=${safeLimit}`,
    );
    return unwrapResults(response);
}

async function getAutoRemediationProblemCatalog(lookbackDays = 30): Promise<AutoRemediationProblemCatalog> {
    const safeDays = Math.max(1, Math.min(365, Number(lookbackDays) || 30));
    const response = await requestJSON<BackendEnvelope<AutoRemediationProblemCatalog>>(
        `/maintenance/auto-remediation/problem-catalog?lookback_days=${safeDays}`,
    );
    return unwrapResult(response) || {};
}

async function getAutoRemediationPolicies(): Promise<AutoRemediationPolicies> {
    const response = await requestJSON<BackendEnvelope<AutoRemediationPolicies>>(
        '/maintenance/auto-remediation/policies',
    );
    return unwrapResult(response) || {};
}

async function upsertAutoRemediationPolicy(args: {
    host: string;
    category: string;
    mode: 'auto_always' | 'ignored' | string;
    updated_by?: string;
}): Promise<{ rule?: AutoRemediationPolicyRule; summary?: AutoRemediationPolicies }> {
    const response = await requestJSON<BackendEnvelope<{ rule?: AutoRemediationPolicyRule; summary?: AutoRemediationPolicies }>>(
        '/maintenance/auto-remediation/policies',
        {
            method: 'PUT',
            body: JSON.stringify({
                host: String(args.host || '').trim(),
                category: String(args.category || '').trim(),
                mode: String(args.mode || '').trim(),
                updated_by: String(args.updated_by || 'frontend'),
            }),
        },
    );
    return unwrapResult(response) || {};
}

async function removeAutoRemediationPolicy(args: {
    host: string;
    category: string;
}): Promise<{ removed?: boolean; summary?: AutoRemediationPolicies }> {
    const query = new URLSearchParams({
        host: String(args.host || '').trim(),
        category: String(args.category || '').trim(),
    });
    const response = await requestJSON<BackendEnvelope<{ removed?: boolean; summary?: AutoRemediationPolicies }>>(
        `/maintenance/auto-remediation/policies?${query.toString()}`,
        {
            method: 'DELETE',
        },
    );
    return unwrapResult(response) || {};
}

export const client = {
    system: {
        runIngestionNow,
        getIngestionStatus,
        emitAutoRefreshEvent,
        ansible: {
            health: getAnsibleHealth,
            repairInterface: repairInterfaceViaAnsible,
            autoRemediation: {
                settings: getAutoRemediationSettings,
                plan: getAutoRemediationPlan,
                run: runAutoRemediation,
                history: getAutoRemediationHistory,
                problemCatalog: getAutoRemediationProblemCatalog,
                policies: getAutoRemediationPolicies,
                setPolicy: upsertAutoRemediationPolicy,
                removePolicy: removeAutoRemediationPolicy,
            },
        },
    },
    ai: {
        getPredictions: getAIPredictions,
    },
    entities: {
        equipment: {
            query: queryEquipment,
            create: createEquipment,
            delete: deleteEquipment,
            createOptions: getEquipmentCreateOptions,
            getMetrics: fetchHostMetricsBundle,
        },
        alerts: {
            query: queryAlerts,
            summary: getAlertsSummary,
            update: updateAlert,
            ignore: ignoreAlert,
            delete: deleteAlert,
        },
        maintenance_recommendations: {
            query: queryMaintenanceRecommendations,
            update: updateMaintenanceRecommendation,
        },
        network_connections: {
            query: queryTopologyConnections,
            create: createTopologyConnection,
            update: updateTopologyConnection,
            delete: deleteTopologyConnection,
        },
        metric_history: {
            query: queryMetricHistory,
        },
    },
};
