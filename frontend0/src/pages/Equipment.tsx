import { useEffect, useMemo, useState, useCallback } from 'react';
import { Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Area, ComposedChart } from 'recharts';
import { ArrowUpDown, Search } from 'lucide-react';

import { client } from '../lib/api';
import type {
    Equipment as EquipmentType,
    EquipmentMetricCategory,
    HostMetricItem,
    HostMetricsBundle,
} from '../lib/types';
import { getEquipmentIcon, getEquipmentTypeLabel, getStatusBg } from '../lib/types';
import { Input } from '@/components/ui/input';
import { useIngestionAutoRefresh } from '../lib/useIngestionAutoRefresh';

type CategoryFilter = EquipmentMetricCategory | 'all';

const CATEGORY_LABELS: Record<CategoryFilter, string> = {
    all: 'All metrics',
    network: 'Network',
    interfaces: 'Interfaces',
    cpu_memory: 'CPU / Memory',
    hardware: 'Hardware',
    storage: 'Storage',
    other: 'Other',
};

function formatClock(clock: number | null) {
    if (!clock || !Number.isFinite(clock)) return '-';
    return new Date(clock * 1000).toLocaleString('fr-FR', {
        day: '2-digit',
        month: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
    });
}

function formatBitsPerSecond(value: number) {
    const units = ['bps', 'Kbps', 'Mbps', 'Gbps', 'Tbps'];
    let v = Math.abs(value);
    let idx = 0;
    while (v >= 1000 && idx < units.length - 1) {
        v /= 1000;
        idx += 1;
    }
    const signed = value < 0 ? -v : v;
    return `${signed.toFixed(idx === 0 ? 0 : 2)} ${units[idx]}`;
}

function formatDurationSeconds(seconds: number) {
    if (!Number.isFinite(seconds) || seconds <= 0) return '0s';
    const d = Math.floor(seconds / 86400);
    const h = Math.floor((seconds % 86400) / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    if (d > 0) return `${d}d ${h}h`;
    if (h > 0) return `${h}h ${m}m`;
    return `${m}m`;
}

function inferUnit(item: HostMetricItem): string {
    const key = item.key.toLowerCase();
    const family = (item.metric_family || '').toLowerCase();

    if (key.includes('icmppingsec') || key.includes('latency')) return 'ms';
    if (key.includes('loss') || key.includes('util') || key.includes('cpu') || key.includes('pused')) return '%';
    if (key.startsWith('net.if.in[') || key.startsWith('net.if.out[') || family.includes('traffic')) return 'bps';
    if (key.includes('uptime')) return 'duration';
    if (key.includes('memory') || key.includes('vfs.fs') || key.includes('used') || key.includes('free')) return 'bytes';
    return '';
}

function formatBytes(value: number) {
    const units = ['B', 'KB', 'MB', 'GB', 'TB', 'PB'];
    let v = Math.abs(value);
    let idx = 0;
    while (v >= 1024 && idx < units.length - 1) {
        v /= 1024;
        idx += 1;
    }
    const signed = value < 0 ? -v : v;
    return `${signed.toFixed(idx === 0 ? 0 : 2)} ${units[idx]}`;
}

function formatMetricValue(item: HostMetricItem, value: number | null) {
    if (value === null || !Number.isFinite(value)) return '-';

    const unit = inferUnit(item);
    if (unit === 'ms') {
        const ms = value <= 10 ? value * 1000 : value;
        return `${ms.toFixed(2)} ms`;
    }
    if (unit === '%') return `${value.toFixed(2)} %`;
    if (unit === 'bps') return formatBitsPerSecond(value);
    if (unit === 'duration') return formatDurationSeconds(value);
    if (unit === 'bytes') return formatBytes(value);
    return `${value.toFixed(4)}`;
}

function formatMetricDisplay(item: HostMetricItem) {
    if (item.latest_value !== null && Number.isFinite(item.latest_value)) {
        return formatMetricValue(item, item.latest_value);
    }
    if (item.latest_display_value && String(item.latest_display_value).trim()) {
        return String(item.latest_display_value);
    }
    return '-';
}

function getMetricDisplayName(item: HostMetricItem): string {
    const key = item.key.toLowerCase();

    if (key.startsWith('net.if.in[')) return 'Trafic entrant interface';
    if (key.startsWith('net.if.out[')) return 'Trafic sortant interface';
    if (key.startsWith('net.if.status[')) return 'Etat operationnel interface';
    if (key.includes('ifadminstatus[') || key.startsWith('net.if.adminstatus[')) return 'Etat administratif interface';
    if (key.includes('icmppingloss')) return 'Perte ICMP';
    if (key.includes('icmppingsec')) return 'Temps de reponse ICMP';
    if (key.includes('icmpping')) return 'Disponibilite ICMP';

    return item.name;
}

export default function Equipment() {
    const [equipment, setEquipment] = useState<EquipmentType[]>([]);
    const [loading, setLoading] = useState(true);
    const [search, setSearch] = useState('');
    const [filterType, setFilterType] = useState('all');
    const [filterStatus, setFilterStatus] = useState('all');
    const [sortBy, setSortBy] = useState<'name'>('name');
    const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');

    const [selectedEq, setSelectedEq] = useState<EquipmentType | null>(null);
    const [selectedCategory, setSelectedCategory] = useState<CategoryFilter>('all');
    const [detailsByHost, setDetailsByHost] = useState<Record<number, HostMetricsBundle>>({});
    const [detailLoadingByHost, setDetailLoadingByHost] = useState<Record<number, boolean>>({});
    const [selectedItemByHost, setSelectedItemByHost] = useState<Record<number, number | null>>({});

    const loadData = useCallback(async () => {
        try {
            const res = await client.entities.equipment.query({ query: {}, limit: 100 });
            setEquipment(res.data?.items || []);
        } catch (error) {
            console.error(error);
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        void loadData();
    }, [loadData]);

    useIngestionAutoRefresh(loadData, 30000);

    const loadHostMetrics = async (hostId: number) => {
        if (detailsByHost[hostId] || detailLoadingByHost[hostId]) return;
        setDetailLoadingByHost((prev) => ({ ...prev, [hostId]: true }));

        try {
            const bundle = await client.entities.equipment.getMetrics(hostId, 2000);
            setDetailsByHost((prev) => ({ ...prev, [hostId]: bundle }));

            setSelectedItemByHost((prev) => {
                if (prev[hostId]) return prev;
                const first = bundle.items.find((item) => item.points.length > 0) || bundle.items[0] || null;
                return { ...prev, [hostId]: first ? first.item_id : null };
            });
        } catch (error) {
            console.error('Failed to load host metrics', error);
        } finally {
            setDetailLoadingByHost((prev) => ({ ...prev, [hostId]: false }));
        }
    };

    const handleSelectEquipment = (eq: EquipmentType) => {
        if (selectedEq?.id === eq.id) {
            setSelectedEq(null);
            return;
        }
        setSelectedEq(eq);
        loadHostMetrics(eq.id);
    };

    const filtered = equipment
        .filter((e) => {
            if (search && !e.name.toLowerCase().includes(search.toLowerCase()) && !e.ip_address.includes(search)) return false;
            if (filterType !== 'all' && e.type !== filterType) return false;
            if (filterStatus !== 'all' && e.status !== filterStatus) return false;
            return true;
        })
        .sort((a, b) => {
            const dir = sortDir === 'asc' ? 1 : -1;
            return a.name.localeCompare(b.name) * dir;
        });

    const toggleSort = (field: 'name') => {
        if (sortBy === field) {
            setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
        } else {
            setSortBy(field);
            setSortDir('asc');
        }
    };

    const selectedBundle = selectedEq ? detailsByHost[selectedEq.id] : null;
    const selectedHostLoading = selectedEq ? Boolean(detailLoadingByHost[selectedEq.id]) : false;

    const filteredMetrics = useMemo(() => {
        if (!selectedBundle) return [];
        if (selectedCategory === 'all') return selectedBundle.items;
        return selectedBundle.items.filter((item) => item.category === selectedCategory);
    }, [selectedBundle, selectedCategory]);

    const categoryCounts = useMemo(() => {
        const counts: Record<CategoryFilter, number> = {
            all: 0,
            network: 0,
            interfaces: 0,
            cpu_memory: 0,
            hardware: 0,
            storage: 0,
            other: 0,
        };
        if (!selectedBundle) return counts;
        counts.all = selectedBundle.items.length;
        selectedBundle.items.forEach((item) => {
            counts[item.category] += 1;
        });
        return counts;
    }, [selectedBundle]);

    const activeMetric = useMemo(() => {
        if (!selectedEq || filteredMetrics.length === 0) return null;
        const selectedItemId = selectedItemByHost[selectedEq.id];
        return filteredMetrics.find((item) => item.item_id === selectedItemId) || filteredMetrics[0];
    }, [filteredMetrics, selectedEq, selectedItemByHost]);

    const graphData = useMemo(() => {
        if (!activeMetric) return [];
        return activeMetric.points
            .filter((point) => point.value !== null && Number.isFinite(point.value))
            .map((point) => ({
            time: new Date(point.clock * 1000).toLocaleTimeString('fr-FR', {
                hour: '2-digit',
                minute: '2-digit',
            }),
            value: Number((point.value as number).toFixed(4)),
        }));
    }, [activeMetric]);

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
                <h1 className="text-2xl font-bold text-white">Equipements Reseau</h1>
                <p className="text-gray-400 text-sm mt-1">Raw metrics per host with detailed values and history graph</p>
            </div>

            <div className="flex flex-wrap gap-3">
                <div className="relative flex-1 min-w-[220px] max-w-sm">
                    <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
                    <Input
                        placeholder="Search by name or IP..."
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        className="pl-9 bg-[#111827] border-[#374151] text-white placeholder:text-gray-500"
                    />
                </div>
                <select
                    value={filterType}
                    onChange={(e) => setFilterType(e.target.value)}
                    className="bg-[#111827] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm"
                >
                    <option value="all">All types</option>
                    <option value="router">Routers</option>
                    <option value="switch">Switches</option>
                    <option value="firewall">Firewalls</option>
                    <option value="access_point">Access points</option>
                    <option value="server">Servers</option>
                </select>
                <select
                    value={filterStatus}
                    onChange={(e) => setFilterStatus(e.target.value)}
                    className="bg-[#111827] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm"
                >
                    <option value="all">All status</option>
                    <option value="online">Online</option>
                    <option value="warning">Warning</option>
                    <option value="critical">Critical</option>
                    <option value="offline">Offline</option>
                </select>
            </div>

            <div className="bg-[#111827] border border-[#374151] rounded-xl overflow-hidden">
                <div className="overflow-x-auto">
                    <table className="w-full">
                        <thead>
                            <tr className="border-b border-[#374151]">
                                <th className="text-left text-xs font-medium text-gray-400 uppercase tracking-wider px-4 py-3 cursor-pointer hover:text-white" onClick={() => toggleSort('name')}>
                                    <div className="flex items-center gap-1">Equipment <ArrowUpDown className="w-3 h-3" /></div>
                                </th>
                                <th className="text-left text-xs font-medium text-gray-400 uppercase tracking-wider px-4 py-3">Type</th>
                                <th className="text-left text-xs font-medium text-gray-400 uppercase tracking-wider px-4 py-3">Status</th>
                                <th className="text-left text-xs font-medium text-gray-400 uppercase tracking-wider px-4 py-3">CPU</th>
                                <th className="text-left text-xs font-medium text-gray-400 uppercase tracking-wider px-4 py-3">Memory</th>
                                <th className="text-left text-xs font-medium text-gray-400 uppercase tracking-wider px-4 py-3">Latency</th>
                            </tr>
                        </thead>
                        <tbody>
                            {filtered.map((eq) => (
                                <tr
                                    key={eq.id}
                                    className={`border-b border-[#374151]/50 hover:bg-[#1F2937] cursor-pointer transition-colors ${selectedEq?.id === eq.id ? 'bg-[#1F2937]' : ''}`}
                                    onClick={() => handleSelectEquipment(eq)}
                                >
                                    <td className="px-4 py-3">
                                        <div className="flex items-center gap-2">
                                            <span className="text-lg">{getEquipmentIcon(eq.type)}</span>
                                            <div>
                                                <p className="text-white text-sm font-medium">{eq.name}</p>
                                                <p className="text-gray-500 text-xs font-mono">{eq.ip_address}</p>
                                            </div>
                                        </div>
                                    </td>
                                    <td className="px-4 py-3 text-gray-300 text-sm">{getEquipmentTypeLabel(eq.type)}</td>
                                    <td className="px-4 py-3">
                                        <span className={`text-xs px-2 py-0.5 rounded-full border ${getStatusBg(eq.status)}`}>{eq.status}</span>
                                    </td>
                                    <td className="px-4 py-3 text-gray-300 text-sm">{eq.cpu_usage}%</td>
                                    <td className="px-4 py-3 text-gray-300 text-sm">{eq.memory_usage}%</td>
                                    <td className="px-4 py-3 text-gray-300 text-sm">{eq.latency}ms</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </div>

            {selectedEq && (
                <div className="bg-[#111827] border border-[#374151] rounded-xl p-5 space-y-5">
                    <div className="flex flex-wrap items-start justify-between gap-4">
                        <div className="flex items-center gap-3">
                            <span className="text-3xl">{getEquipmentIcon(selectedEq.type)}</span>
                            <div>
                                <h3 className="text-white font-semibold text-lg">{selectedEq.name}</h3>
                                <p className="text-gray-400 text-sm">{getEquipmentTypeLabel(selectedEq.type)} - {selectedEq.ip_address}</p>
                            </div>
                        </div>
                        <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs min-w-[320px]">
                            <div className="bg-[#1F2937] border border-[#374151] rounded-lg p-2 text-center">
                                <p className="text-gray-400">Metrics</p>
                                <p className="text-white font-semibold">{selectedBundle?.items.length || 0}</p>
                            </div>
                            <div className="bg-[#1F2937] border border-[#374151] rounded-lg p-2 text-center">
                                <p className="text-gray-400">With values</p>
                                <p className="text-white font-semibold">
                                    {
                                        selectedBundle?.items.filter(
                                            (item) => item.latest_value !== null || Boolean(item.latest_display_value),
                                        ).length || 0
                                    }
                                </p>
                            </div>
                            <div className="bg-[#1F2937] border border-[#374151] rounded-lg p-2 text-center">
                                <p className="text-gray-400">CPU</p>
                                <p className="text-emerald-400 font-semibold">{selectedEq.cpu_usage}%</p>
                            </div>
                            <div className="bg-[#1F2937] border border-[#374151] rounded-lg p-2 text-center">
                                <p className="text-gray-400">Memory</p>
                                <p className="text-blue-400 font-semibold">{selectedEq.memory_usage}%</p>
                            </div>
                        </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                        {(Object.keys(CATEGORY_LABELS) as CategoryFilter[]).map((category) => (
                            <button
                                key={category}
                                onClick={() => setSelectedCategory(category)}
                                className={`px-3 py-1.5 rounded-md text-xs border transition-colors ${selectedCategory === category
                                    ? 'bg-blue-500/20 border-blue-500/40 text-blue-300'
                                    : 'bg-[#1F2937] border-[#374151] text-gray-300 hover:text-white'
                                    }`}
                            >
                                {CATEGORY_LABELS[category]} ({categoryCounts[category] || 0})
                            </button>
                        ))}
                    </div>

                    {selectedHostLoading && (
                        <div className="bg-[#1F2937] border border-[#374151] rounded-lg p-5 text-gray-300 text-sm">
                            Loading raw metrics for this host...
                        </div>
                    )}

                    {!selectedHostLoading && selectedBundle && (
                        <div className="grid grid-cols-1 xl:grid-cols-[460px,1fr] gap-4">
                            <div className="bg-[#0F172A] border border-[#374151] rounded-lg">
                                <div className="px-4 py-3 border-b border-[#374151]">
                                    <p className="text-white font-medium text-sm">
                                        Metric list ({filteredMetrics.length})
                                    </p>
                                    <p className="text-gray-400 text-xs mt-0.5">
                                        Click any metric to see its timeline
                                    </p>
                                </div>
                                <div className="max-h-[460px] overflow-y-auto">
                                    {filteredMetrics.length === 0 && (
                                        <div className="px-4 py-6 text-sm text-gray-400">No metrics in this category.</div>
                                    )}
                                    {filteredMetrics.map((item) => {
                                        const isActive = activeMetric?.item_id === item.item_id;
                                        return (
                                            <button
                                                key={item.item_id}
                                                onClick={() => {
                                                    if (!selectedEq) return;
                                                    setSelectedItemByHost((prev) => ({ ...prev, [selectedEq.id]: item.item_id }));
                                                }}
                                                className={`w-full text-left px-4 py-3 border-b border-[#1F2937] transition-colors ${isActive ? 'bg-blue-500/10' : 'hover:bg-[#1F2937]'}`}
                                            >
                                                <div className="flex items-start justify-between gap-3">
                                                    <div className="min-w-0">
                                                        <p className="text-white text-sm font-medium truncate">{getMetricDisplayName(item)}</p>
                                                        <p className="text-gray-500 text-xs font-mono truncate">{item.key}</p>
                                                        <div className="flex items-center gap-2 mt-1">
                                                            <span className="text-[11px] px-1.5 py-0.5 rounded bg-[#111827] text-gray-300 border border-[#374151]">
                                                                {CATEGORY_LABELS[item.category]}
                                                            </span>
                                                            {item.interface_name && (
                                                                <span className="text-[11px] px-1.5 py-0.5 rounded bg-[#111827] text-gray-300 border border-[#374151]">
                                                                    {item.interface_name}
                                                                </span>
                                                            )}
                                                        </div>
                                                    </div>
                                                    <div className="text-right flex-shrink-0">
                                                        <p className="text-emerald-300 text-xs font-semibold">
                                                            {formatMetricDisplay(item)}
                                                        </p>
                                                        <p className="text-gray-500 text-[11px] mt-1">{formatClock(item.latest_clock)}</p>
                                                    </div>
                                                </div>
                                            </button>
                                        );
                                    })}
                                </div>
                            </div>

                            <div className="bg-[#0F172A] border border-[#374151] rounded-lg p-4">
                                {!activeMetric && (
                                    <div className="h-[460px] flex items-center justify-center text-gray-400 text-sm">
                                        Select a metric to display graph.
                                    </div>
                                )}

                                {activeMetric && (
                                    <div className="space-y-4">
                                        <div className="flex flex-wrap items-start justify-between gap-3">
                                            <div>
                                                <h4 className="text-white font-semibold">{getMetricDisplayName(activeMetric)}</h4>
                                                <p className="text-gray-400 text-xs font-mono mt-1">{activeMetric.key}</p>
                                                <div className="flex gap-2 mt-2 text-[11px]">
                                                    <span className="px-1.5 py-0.5 rounded bg-[#111827] border border-[#374151] text-gray-300">
                                                        {CATEGORY_LABELS[activeMetric.category]}
                                                    </span>
                                                    {activeMetric.interface_name && (
                                                        <span className="px-1.5 py-0.5 rounded bg-[#111827] border border-[#374151] text-gray-300">
                                                            {activeMetric.interface_name}
                                                        </span>
                                                    )}
                                                </div>
                                            </div>
                                            <div className="text-right">
                                                <p className="text-gray-400 text-xs">Latest value</p>
                                                <p className="text-emerald-300 text-sm font-semibold">
                                                    {formatMetricDisplay(activeMetric)}
                                                </p>
                                                <p className="text-gray-500 text-[11px] mt-1">{formatClock(activeMetric.latest_clock)}</p>
                                            </div>
                                        </div>

                                        {graphData.length > 0 ? (
                                            <ResponsiveContainer width="100%" height={340}>
                                                <ComposedChart data={graphData}>
                                                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                                                    <XAxis dataKey="time" stroke="#64748B" fontSize={11} />
                                                    <YAxis stroke="#64748B" fontSize={11} />
                                                    <Tooltip
                                                        contentStyle={{
                                                            backgroundColor: '#0B1120',
                                                            border: '1px solid #334155',
                                                            borderRadius: '8px',
                                                            color: '#E2E8F0',
                                                        }}
                                                    />
                                                    <Area type="monotone" dataKey="value" stroke="#2563EB" fill="#2563EB" fillOpacity={0.2} />
                                                    <Line type="monotone" dataKey="value" stroke="#38BDF8" strokeWidth={2} dot={false} />
                                                </ComposedChart>
                                            </ResponsiveContainer>
                                        ) : (
                                            <div className="h-[340px] flex items-center justify-center text-gray-400 text-sm border border-dashed border-[#334155] rounded-lg">
                                                No history yet for this metric.
                                            </div>
                                        )}
                                    </div>
                                )}
                            </div>
                        </div>
                    )}
                </div>
            )}
        </div>
    );
}
