export interface Equipment {
    id: number;
    name: string;
    type: 'switch' | 'router' | 'firewall' | 'access_point' | 'server';
    ip_address: string;
    location: string;
    status: 'online' | 'warning' | 'critical' | 'offline';
    health_score: number;
    risk_score: number;
    cpu_usage: number;
    memory_usage: number;
    bandwidth_usage: number;
    latency: number;
    packet_loss: number;
    uptime_hours: number;
    firmware_version: string;
    last_maintenance: string;
    created_at: string;
}

export interface Alert {
    id: number;
    equipment_id: number;
    severity: 'critical' | 'warning' | 'info';
    type: 'anomaly' | 'threshold' | 'prediction' | 'system';
    message: string;
    metric_name: string;
    metric_value: number;
    threshold_value: number;
    is_resolved: boolean;
    resolved_at: string | null;
    is_ignored?: boolean;
    ignored_at?: string | null;
    created_at: string;
    occurrence_count?: number;
}

export interface MaintenanceRecommendation {
    id: number;
    equipment_id: number;
    priority: 'high' | 'medium' | 'low';
    action_type: 'replacement' | 'firmware_update' | 'cleaning' | 'reconfiguration' | 'inspection';
    description: string;
    reason: string;
    estimated_downtime: string;
    status: 'pending' | 'approved' | 'rejected' | 'automated' | 'completed';
    validated_by: string | null;
    validated_at: string | null;
    created_at: string;
    occurrence_count?: number;
}

export interface MetricHistory {
    id: number;
    equipment_id: number;
    metric_name: string;
    value: number;
    recorded_at: string;
}

export type EquipmentMetricCategory =
    | 'network'
    | 'interfaces'
    | 'cpu_memory'
    | 'hardware'
    | 'storage'
    | 'other';

export interface HostMetricPoint {
    history_id: number;
    clock: number;
    value: number | null;
    raw_value?: string | null;
    display_value?: string | null;
    value_type?: number | null;
    collected_at: string | null;
}

export interface HostMetricItem {
    item_id: number;
    zabbix_item_id: string;
    key: string;
    name: string;
    category: EquipmentMetricCategory;
    interface_name: string | null;
    metric_family: string | null;
    value_type: number;
    latest_value: number | null;
    latest_raw_value: string | null;
    latest_display_value: string | null;
    last_known_display_value: string | null;
    data_state: 'fresh' | 'stale' | 'host_down' | 'unknown';
    is_stale: boolean;
    host_down: boolean;
    latest_clock: number | null;
    points: HostMetricPoint[];
}

export interface HostMetricsBundle {
    host_id: number;
    host_name: string;
    items: HostMetricItem[];
}

export interface NetworkConnection {
    id: number;
    source_equipment_id: number;
    target_equipment_id: number;
    connection_type: 'ethernet' | 'fiber' | 'wireless';
    bandwidth_capacity: string;
    status: 'active' | 'degraded' | 'down';
}

// Helper functions
export const getStatusColor = (status: string) => {
    switch (status) {
        case 'online': case 'active': return 'text-emerald-400';
        case 'warning': case 'degraded': return 'text-amber-400';
        case 'critical': return 'text-red-400';
        case 'offline': case 'down': return 'text-gray-500';
        default: return 'text-gray-400';
    }
};

export const getStatusBg = (status: string) => {
    switch (status) {
        case 'online': case 'active': return 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30';
        case 'warning': case 'degraded': return 'bg-amber-500/20 text-amber-400 border-amber-500/30';
        case 'critical': return 'bg-red-500/20 text-red-400 border-red-500/30';
        case 'offline': case 'down': return 'bg-gray-500/20 text-gray-400 border-gray-500/30';
        default: return 'bg-gray-500/20 text-gray-400 border-gray-500/30';
    }
};

export const getSeverityBg = (severity: string) => {
    switch (severity) {
        case 'critical': return 'bg-red-500/20 text-red-400 border-red-500/30';
        case 'warning': return 'bg-amber-500/20 text-amber-400 border-amber-500/30';
        case 'info': return 'bg-blue-500/20 text-blue-400 border-blue-500/30';
        default: return 'bg-gray-500/20 text-gray-400 border-gray-500/30';
    }
};

export const getPriorityBg = (priority: string) => {
    switch (priority) {
        case 'high': return 'bg-red-500/20 text-red-400 border-red-500/30';
        case 'medium': return 'bg-amber-500/20 text-amber-400 border-amber-500/30';
        case 'low': return 'bg-blue-500/20 text-blue-400 border-blue-500/30';
        default: return 'bg-gray-500/20 text-gray-400 border-gray-500/30';
    }
};

export const getHealthColor = (score: number) => {
    if (score >= 80) return '#10B981';
    if (score >= 50) return '#F59E0B';
    return '#EF4444';
};

export const getEquipmentIcon = (type: string) => {
    switch (type) {
        case 'router': return '\u{1F500}';
        case 'switch': return '\u{1F50C}';
        case 'firewall': return '\u{1F6E1}';
        case 'access_point': return '\u{1F4E1}';
        case 'server': return '\u{1F5A5}';
        default: return '\u{1F4E6}';
    }
};

export const getEquipmentTypeLabel = (type: string) => {
    switch (type) {
        case 'router': return 'Routeur';
        case 'switch': return 'Switch';
        case 'firewall': return 'Pare-feu';
        case 'access_point': return "Point d'acces";
        case 'server': return 'Serveur';
        default: return type;
    }
};

export const getActionTypeLabel = (type: string) => {
    switch (type) {
        case 'replacement': return 'Remplacement';
        case 'firmware_update': return 'Mise a jour firmware';
        case 'cleaning': return 'Nettoyage';
        case 'reconfiguration': return 'Reconfiguration';
        case 'inspection': return 'Inspection';
        default: return type;
    }
};

export const getStatusLabel = (status: string) => {
    switch (status) {
        case 'pending': return 'En attente';
        case 'approved': return 'Approuve';
        case 'rejected': return 'Rejete';
        case 'automated': return 'Automatise';
        case 'completed': return 'Termine';
        default: return status;
    }
};

