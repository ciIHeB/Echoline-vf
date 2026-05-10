import { useState, useEffect, useMemo, useCallback } from 'react';
import { client } from '../lib/api';
import type { MetricHistory as MetricHistoryType, Equipment as EquipmentType } from '../lib/types';
import { getEquipmentIcon, getEquipmentTypeLabel } from '../lib/types';
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, AreaChart, Area, CartesianGrid } from 'recharts';
import { useIngestionAutoRefresh } from '../lib/useIngestionAutoRefresh';

const METRIC_COLORS: Record<string, string> = {
    cpu: '#3B82F6',
    memory: '#8B5CF6',
    bandwidth: '#10B981',
    latency: '#F59E0B',
    packet_loss: '#EF4444',
};

const METRIC_LABELS: Record<string, string> = {
    cpu: 'CPU (%)',
    memory: 'Memoire (%)',
    bandwidth: 'Bande passante (%)',
    latency: 'Latence (ms)',
    packet_loss: 'Perte de paquets (%)',
};

export default function MetricHistory() {
    const [metrics, setMetrics] = useState<MetricHistoryType[]>([]);
    const [equipment, setEquipment] = useState<EquipmentType[]>([]);
    const [loading, setLoading] = useState(true);
    const [selectedEquipment, setSelectedEquipment] = useState<number | 'all'>('all');
    const [selectedMetric, setSelectedMetric] = useState<string>('cpu');

    const loadData = useCallback(async () => {
        try {
            const [metricRes, eqRes] = await Promise.all([
                client.entities.metric_history.query({ query: {}, sort: 'recorded_at', limit: 3000 }),
                client.entities.equipment.query({ query: {}, limit: 50 }),
            ]);
            setMetrics(metricRes.data?.items || []);
            setEquipment(eqRes.data?.items || []);
        } catch (e) {
            console.error(e);
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        void loadData();
    }, [loadData]);

    useIngestionAutoRefresh(loadData, 30000);

    const availableMetricNames = useMemo(() => {
        const ordered = Object.keys(METRIC_LABELS);
        if (selectedEquipment === 'all') {
            const available = new Set(metrics.map((m) => m.metric_name));
            return ordered.filter((name) => available.has(name as MetricHistoryType['metric_name']));
        }

        const available = new Set(
            metrics
                .filter((m) => m.equipment_id === selectedEquipment)
                .map((m) => m.metric_name),
        );
        return ordered.filter((name) => available.has(name as MetricHistoryType['metric_name']));
    }, [metrics, selectedEquipment]);

    useEffect(() => {
        if (availableMetricNames.length === 0) return;
        if (!availableMetricNames.includes(selectedMetric)) {
            setSelectedMetric(availableMetricNames[0]);
        }
    }, [availableMetricNames, selectedMetric]);

    // Filter metrics
    const filteredMetrics = metrics.filter(m => {
        if (selectedEquipment !== 'all' && m.equipment_id !== selectedEquipment) return false;
        if (m.metric_name !== selectedMetric) return false;
        return true;
    });

    // Group by equipment for chart
    const equipmentIds = selectedEquipment === 'all'
        ? [...new Set(filteredMetrics.map(m => m.equipment_id))]
        : [selectedEquipment];

    // Build chart data: timestamps as x-axis, each equipment as a series
    const timeMap = new Map<string, Record<string, number>>();
    filteredMetrics.forEach(m => {
        const time = new Date(m.recorded_at).toLocaleString('fr-FR', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
        if (!timeMap.has(time)) timeMap.set(time, {});
        const eqName = equipment.find(e => e.id === m.equipment_id)?.name || `#${m.equipment_id}`;
        timeMap.get(time)![eqName] = m.value;
    });

    const chartData = Array.from(timeMap.entries()).map(([time, values]) => ({ time, ...values }));
    const seriesNames = [...new Set(filteredMetrics.map(m => equipment.find(e => e.id === m.equipment_id)?.name || `#${m.equipment_id}`))];

    const lineColors = ['#3B82F6', '#10B981', '#F59E0B', '#EF4444', '#8B5CF6', '#EC4899', '#06B6D4', '#F97316'];

    // Equipment with metrics available
    const equipmentWithMetrics = [...new Set(metrics.map(m => m.equipment_id))];

    // Current values for selected equipment
    const currentValues = selectedEquipment !== 'all'
        ? equipment.find(e => e.id === selectedEquipment)
        : null;
    const selectedEquipmentMetricNames = useMemo(() => {
        if (selectedEquipment === 'all') return new Set<string>();
        return new Set(
            metrics
                .filter((m) => m.equipment_id === selectedEquipment)
                .map((m) => m.metric_name),
        );
    }, [metrics, selectedEquipment]);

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
                <h1 className="text-2xl font-bold text-white">Historique & Tendances</h1>
                <p className="text-gray-400 text-sm mt-1">Analyse temporelle des metriques reseau</p>
            </div>

            {/* Filters */}
            <div className="flex flex-wrap gap-3">
                <select
                    value={String(selectedEquipment)}
                    onChange={e => setSelectedEquipment(e.target.value === 'all' ? 'all' : Number(e.target.value))}
                    className="bg-[#111827] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm"
                >
                    <option value="all">Tous les equipements</option>
                    {equipment.filter(e => equipmentWithMetrics.includes(e.id)).map(eq => (
                        <option key={eq.id} value={eq.id}>{getEquipmentIcon(eq.type)} {eq.name}</option>
                    ))}
                </select>
                <div className="flex gap-1 bg-[#111827] border border-[#374151] rounded-lg p-1">
                    {Object.entries(METRIC_LABELS).map(([key, label]) => (
                        <button
                            key={key}
                            onClick={() => {
                                if (availableMetricNames.includes(key)) {
                                    setSelectedMetric(key);
                                }
                            }}
                            disabled={!availableMetricNames.includes(key)}
                            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-all ${selectedMetric === key
                                ? 'text-white shadow-sm'
                                : availableMetricNames.includes(key)
                                    ? 'text-gray-400 hover:text-white'
                                    : 'text-gray-600 cursor-not-allowed'
                                }`}
                            style={selectedMetric === key ? { backgroundColor: METRIC_COLORS[key] + '33', color: METRIC_COLORS[key] } : {}}
                        >
                            {label.split(' ')[0]}
                        </button>
                    ))}
                </div>
            </div>

            {/* Current Values for selected equipment */}
            {currentValues && (
                <div className="grid grid-cols-5 gap-3">
                    {[
                        { key: 'cpu', label: 'CPU', value: currentValues.cpu_usage, unit: '%' },
                        { key: 'memory', label: 'Memoire', value: currentValues.memory_usage, unit: '%' },
                        { key: 'bandwidth', label: 'Bande passante', value: currentValues.bandwidth_usage, unit: '%' },
                        { key: 'latency', label: 'Latence', value: currentValues.latency, unit: 'ms' },
                        { key: 'packet_loss', label: 'Perte paquets', value: currentValues.packet_loss, unit: '%' },
                    ].map(m => (
                        <div
                            key={m.key}
                            className={`rounded-xl p-3 text-center border cursor-pointer transition-all ${selectedMetric === m.key
                                ? 'border-blue-500/50 bg-blue-500/10'
                                : 'border-[#374151] bg-[#111827] hover:border-[#4B5563]'
                                }`}
                            onClick={() => {
                                const available = selectedEquipment === 'all' || selectedEquipmentMetricNames.has(m.key);
                                if (available) setSelectedMetric(m.key);
                            }}
                        >
                            <p className="text-xs text-gray-400 mb-1">{m.label}</p>
                            <p
                                className="text-xl font-bold"
                                style={{
                                    color: (selectedEquipment === 'all' || selectedEquipmentMetricNames.has(m.key))
                                        ? METRIC_COLORS[m.key]
                                        : '#6B7280',
                                }}
                            >
                                {(selectedEquipment === 'all' || selectedEquipmentMetricNames.has(m.key))
                                    ? `${m.value}${m.unit}`
                                    : 'N/A'}
                            </p>
                        </div>
                    ))}
                </div>
            )}

            {/* Main Chart */}
            <div className="bg-[#111827] border border-[#374151] rounded-xl p-5">
                <div className="flex items-center justify-between mb-4">
                    <h2 className="text-white font-semibold">
                        {METRIC_LABELS[selectedMetric]} - {selectedEquipment === 'all' ? 'Tous les equipements' : equipment.find(e => e.id === selectedEquipment)?.name}
                    </h2>
                    <div className="flex items-center gap-2">
                        {seriesNames.map((name, i) => (
                            <div key={name} className="flex items-center gap-1 text-xs text-gray-400">
                                <div className="w-3 h-1 rounded" style={{ backgroundColor: lineColors[i % lineColors.length] }} />
                                {name}
                            </div>
                        ))}
                    </div>
                </div>
                {chartData.length > 0 ? (
                    <ResponsiveContainer width="100%" height={350}>
                        <AreaChart data={chartData}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                            <XAxis dataKey="time" stroke="#6B7280" fontSize={11} />
                            <YAxis stroke="#6B7280" fontSize={11} />
                            <Tooltip
                                contentStyle={{ backgroundColor: '#1F2937', border: '1px solid #374151', borderRadius: '8px', color: '#F9FAFB' }}
                                labelStyle={{ color: '#9CA3AF' }}
                            />
                            {seriesNames.map((name, i) => (
                                <Area
                                    key={name}
                                    type="monotone"
                                    dataKey={name}
                                    stroke={lineColors[i % lineColors.length]}
                                    fill={lineColors[i % lineColors.length]}
                                    fillOpacity={0.1}
                                    strokeWidth={2}
                                    dot={{ r: 3, fill: lineColors[i % lineColors.length] }}
                                />
                            ))}
                        </AreaChart>
                    </ResponsiveContainer>
                ) : (
                    <div className="flex items-center justify-center h-[350px] text-gray-500">
                        {selectedEquipment !== 'all' && availableMetricNames.length === 0 ? 'Aucune métrique compatible pour cet équipement' : 'Aucune donnée disponible pour cette sélection'}
                    </div>
                )}
            </div>

            {/* Equipment Summary Table */}
            <div className="bg-[#111827] border border-[#374151] rounded-xl p-5">
                <h2 className="text-white font-semibold mb-4">Resume des Equipements Monitores</h2>
                <div className="overflow-x-auto">
                    <table className="w-full">
                        <thead>
                            <tr className="border-b border-[#374151]">
                                <th className="text-left text-xs font-medium text-gray-400 uppercase px-3 py-2">Equipement</th>
                                <th className="text-center text-xs font-medium text-gray-400 uppercase px-3 py-2">Points de donnees</th>
                                <th className="text-center text-xs font-medium text-gray-400 uppercase px-3 py-2">Metriques</th>
                                <th className="text-center text-xs font-medium text-gray-400 uppercase px-3 py-2">Derniere valeur</th>
                            </tr>
                        </thead>
                        <tbody>
                            {equipment.filter(e => equipmentWithMetrics.includes(e.id)).map(eq => {
                                const eqMetrics = metrics.filter(m => m.equipment_id === eq.id);
                                const metricTypes = [...new Set(eqMetrics.map(m => m.metric_name))];
                                const lastMetric = eqMetrics[eqMetrics.length - 1];
                                return (
                                    <tr
                                        key={eq.id}
                                        className={`border-b border-[#374151]/50 hover:bg-[#1F2937] cursor-pointer ${selectedEquipment === eq.id ? 'bg-[#1F2937]' : ''}`}
                                        onClick={() => setSelectedEquipment(eq.id)}
                                    >
                                        <td className="px-3 py-2">
                                            <div className="flex items-center gap-2">
                                                <span>{getEquipmentIcon(eq.type)}</span>
                                                <span className="text-white text-sm">{eq.name}</span>
                                            </div>
                                        </td>
                                        <td className="px-3 py-2 text-center text-gray-300 text-sm">{eqMetrics.length}</td>
                                        <td className="px-3 py-2 text-center">
                                            <div className="flex justify-center gap-1">
                                                {metricTypes.map(t => (
                                                    <span key={t} className="text-xs px-1.5 py-0.5 rounded" style={{ backgroundColor: METRIC_COLORS[t] + '22', color: METRIC_COLORS[t] }}>
                                                        {t}
                                                    </span>
                                                ))}
                                            </div>
                                        </td>
                                        <td className="px-3 py-2 text-center text-gray-300 text-sm">
                                            {lastMetric ? `${lastMetric.value} (${lastMetric.metric_name})` : '-'}
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    );
}

