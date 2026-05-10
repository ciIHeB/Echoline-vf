import { useState, useEffect, useRef, useCallback } from 'react';
import { client } from '../lib/api';
import type { Equipment, NetworkConnection, Alert } from '../lib/types';
import { getEquipmentIcon, getEquipmentTypeLabel, getStatusBg } from '../lib/types';
import { Info, ZoomIn, ZoomOut, Maximize2, Plus, Trash2, Edit, Link, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { toast } from 'sonner';
import { useIngestionAutoRefresh } from '../lib/useIngestionAutoRefresh';

interface NodePosition {
    x: number;
    y: number;
}

interface LocationZone {
    key: string;
    label: string;
    x: number;
    y: number;
    width: number;
    height: number;
}

type HostRole = 'switch' | 'router' | 'server' | 'pc';

function roleToEquipmentType(role: HostRole): Equipment['type'] {
    switch (role) {
        case 'switch':
            return 'switch';
        case 'router':
            return 'router';
        case 'server':
            return 'server';
        case 'pc':
            return 'access_point';
        default:
            return 'switch';
    }
}

type EquipmentFormState = {
    host: string;
    name: string;
    role: HostRole;
    monitor_via: 'auto' | 'snmp' | 'agent';
    ip_address: string;
    dns: string;
    port: string;
    group_name: string;
    template_name: string;
    snmp_community: string;
    location: string;
    status: Equipment['status'];
};

type CreateOptionsState = {
    groups: string[];
    templates: string[];
    defaults_by_role: Record<
        HostRole,
        {
            monitor_via?: 'auto' | 'snmp' | 'agent';
            group_name?: string;
            template_name?: string;
            port?: string;
        }
    >;
};

type ConnectionFormState = Omit<NetworkConnection, 'id'>;
type ConnectionEditFormState = Pick<NetworkConnection, 'connection_type' | 'bandwidth_capacity' | 'status'>;

const DEFAULT_NEW_EQUIPMENT: EquipmentFormState = {
    host: '',
    name: '',
    role: 'switch',
    monitor_via: 'snmp',
    ip_address: '',
    dns: '',
    port: '161',
    group_name: '',
    template_name: '',
    snmp_community: 'public',
    location: '',
    status: 'online',
};

const DEFAULT_NEW_CONNECTION: ConnectionFormState = {
    source_equipment_id: 0,
    target_equipment_id: 0,
    connection_type: 'ethernet',
    bandwidth_capacity: '1Gbps',
    status: 'active',
};

const DEFAULT_EDIT_CONNECTION: ConnectionEditFormState = {
    connection_type: 'ethernet',
    bandwidth_capacity: '1Gbps',
    status: 'active',
};

const ROLE_CREATION_FALLBACKS: Record<
    HostRole,
    { monitor_via: 'auto' | 'snmp' | 'agent'; group_name: string; template_name: string; port: string }
> = {
    switch: {
        monitor_via: 'snmp',
        group_name: 'Network/Switchers',
        template_name: 'Cisco IOS by SNMP',
        port: '161',
    },
    router: {
        monitor_via: 'snmp',
        group_name: 'Network/Routers',
        template_name: 'Cisco IOS by SNMP',
        port: '161',
    },
    server: {
        monitor_via: 'agent',
        group_name: 'Servers/Linux',
        template_name: 'Linux by Zabbix agent',
        port: '10050',
    },
    pc: {
        monitor_via: 'agent',
        group_name: 'Clients/PCs',
        template_name: 'Linux by Zabbix agent',
        port: '10050',
    },
};

const TOPOLOGY_WIDTH = 960;
const TOPOLOGY_HEIGHT = 620;
const TOPOLOGY_PADDING = 28;
const TOPOLOGY_GAP_X = 18;
const TOPOLOGY_GAP_Y = 18;
const TOPOLOGY_POSITIONS_STORAGE_KEY = 'topology_positions_location_v2';
const LOCATION_UNASSIGNED_LABEL = 'Unassigned';

function normalizeLocationKey(value: string | null | undefined): string {
    const text = String(value || '').trim().replace(/\s+/g, ' ');
    if (!text) return LOCATION_UNASSIGNED_LABEL.toLowerCase();
    return text.toLowerCase();
}

function displayLocationLabel(value: string | null | undefined): string {
    const text = String(value || '').trim().replace(/\s+/g, ' ');
    if (!text || text.toLowerCase() === 'n/a') return LOCATION_UNASSIGNED_LABEL;
    return text;
}

function buildLocationZones(eqData: Equipment[]): LocationZone[] {
    const uniqueLocations = Array.from(
        new Set(
            eqData.map((eq) => displayLocationLabel(eq.location)),
        ),
    );
    uniqueLocations.sort((left, right) => left.localeCompare(right));

    const count = Math.max(1, uniqueLocations.length);
    const columns = count <= 2 ? count : 2;
    const rows = Math.ceil(count / columns);

    const width = (TOPOLOGY_WIDTH - (TOPOLOGY_PADDING * 2) - ((columns - 1) * TOPOLOGY_GAP_X)) / columns;
    const height = (TOPOLOGY_HEIGHT - (TOPOLOGY_PADDING * 2) - ((rows - 1) * TOPOLOGY_GAP_Y)) / rows;

    return uniqueLocations.map((location, index) => {
        const col = index % columns;
        const row = Math.floor(index / columns);
        return {
            key: normalizeLocationKey(location),
            label: location,
            x: TOPOLOGY_PADDING + (col * (width + TOPOLOGY_GAP_X)),
            y: TOPOLOGY_PADDING + (row * (height + TOPOLOGY_GAP_Y)),
            width,
            height,
        };
    });
}

function buildDefaultPositionsByLocation(
    eqData: Equipment[],
    zones: LocationZone[],
): Map<number, NodePosition> {
    const positions = new Map<number, NodePosition>();
    const zonesByKey = new Map(zones.map((zone) => [zone.key, zone]));
    const groupMap = new Map<string, Equipment[]>();

    eqData.forEach((eq) => {
        const key = normalizeLocationKey(eq.location);
        const existing = groupMap.get(key) || [];
        existing.push(eq);
        groupMap.set(key, existing);
    });

    zones.forEach((zone) => {
        const items = groupMap.get(zone.key) || [];
        if (!items.length) return;

        const columns = Math.max(1, Math.ceil(Math.sqrt(items.length)));
        const rows = Math.max(1, Math.ceil(items.length / columns));

        const leftPad = 40;
        const rightPad = 40;
        const topPad = 64;
        const bottomPad = 34;

        const usableWidth = Math.max(60, zone.width - leftPad - rightPad);
        const usableHeight = Math.max(60, zone.height - topPad - bottomPad);
        const cellWidth = usableWidth / columns;
        const cellHeight = usableHeight / rows;

        items.forEach((eq, index) => {
            const col = index % columns;
            const row = Math.floor(index / columns);
            positions.set(eq.id, {
                x: zone.x + leftPad + (col * cellWidth) + (cellWidth / 2),
                y: zone.y + topPad + (row * cellHeight) + (cellHeight / 2),
            });
        });
    });

    eqData.forEach((eq) => {
        if (positions.has(eq.id)) return;
        const fallbackZone = zonesByKey.get(normalizeLocationKey(eq.location)) || zones[0];
        positions.set(eq.id, {
            x: fallbackZone.x + (fallbackZone.width / 2),
            y: fallbackZone.y + (fallbackZone.height / 2),
        });
    });

    return positions;
}

// --- Modal Overlay ---
function ModalOverlay({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: React.ReactNode }) {
    if (!open) return null;
    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm" onClick={onClose}>
            <div className="bg-[#111827] border border-[#374151] rounded-2xl p-6 w-full max-w-md shadow-2xl" onClick={e => e.stopPropagation()}>
                <div className="flex items-center justify-between mb-4">
                    <h3 className="text-white font-semibold text-lg">{title}</h3>
                    <button onClick={onClose} className="text-gray-400 hover:text-white"><X className="w-5 h-5" /></button>
                </div>
                {children}
            </div>
        </div>
    );
}

export default function Topology() {
    const [equipment, setEquipment] = useState<Equipment[]>([]);
    const [connections, setConnections] = useState<NetworkConnection[]>([]);
    const [alerts, setAlerts] = useState<Alert[]>([]);
    const [selectedNode, setSelectedNode] = useState<Equipment | null>(null);
    const [selectedConnection, setSelectedConnection] = useState<NetworkConnection | null>(null);
    const [loading, setLoading] = useState(true);
    const [zoom, setZoom] = useState(1);
    const svgRef = useRef<SVGSVGElement>(null);

    // Drag state
    const [nodePositions, setNodePositions] = useState<Map<number, NodePosition>>(new Map());
    const [locationZones, setLocationZones] = useState<LocationZone[]>([]);
    const [draggingId, setDraggingId] = useState<number | null>(null);
    const dragOffset = useRef<{ dx: number; dy: number }>({ dx: 0, dy: 0 });

    // Modal states
    const [showAddEquipment, setShowAddEquipment] = useState(false);
    const [showAddConnection, setShowAddConnection] = useState(false);
    const [showEditConnection, setShowEditConnection] = useState(false);
    const [createOptions, setCreateOptions] = useState<CreateOptionsState | null>(null);
    const [createOptionsLoading, setCreateOptionsLoading] = useState(false);

    // Form states
    const [newEq, setNewEq] = useState<EquipmentFormState>(DEFAULT_NEW_EQUIPMENT);
    const [newConn, setNewConn] = useState<ConnectionFormState>(DEFAULT_NEW_CONNECTION);
    const [editConn, setEditConn] = useState<ConnectionEditFormState>(DEFAULT_EDIT_CONNECTION);

    const getRoleDefaults = useCallback((role: HostRole) => {
        const fromApi = createOptions?.defaults_by_role?.[role];
        const fallback = ROLE_CREATION_FALLBACKS[role];
        return {
            monitor_via: fromApi?.monitor_via || fallback.monitor_via,
            group_name: fromApi?.group_name || fallback.group_name,
            template_name: fromApi?.template_name || fallback.template_name,
            port: fromApi?.port || fallback.port,
        };
    }, [createOptions]);

    useEffect(() => {
        if (!showAddEquipment || createOptionsLoading || createOptions) return;

        let cancelled = false;
        const loadCreateOptions = async () => {
            setCreateOptionsLoading(true);
            try {
                const response = await Promise.race([
                    client.entities.equipment.createOptions(),
                    new Promise<never>((_, reject) => {
                        setTimeout(() => reject(new Error('create-options timeout')), 7000);
                    }),
                ]);
                const payload = response.data || {};
                if (cancelled) return;
                setCreateOptions({
                    groups: Array.isArray(payload.groups) ? payload.groups : [],
                    templates: Array.isArray(payload.templates) ? payload.templates : [],
                    defaults_by_role: (payload.defaults_by_role || {}) as CreateOptionsState['defaults_by_role'],
                });

                const defaults = getRoleDefaults(newEq.role);
                setNewEq((prev) => ({
                    ...prev,
                    monitor_via: defaults.monitor_via,
                    group_name: prev.group_name || defaults.group_name,
                    template_name: prev.template_name || defaults.template_name,
                    port: prev.port || defaults.port,
                }));
            } catch (e) {
                console.error('create-options failed, using local defaults', e);
            } finally {
                if (!cancelled) setCreateOptionsLoading(false);
            }
        };

        loadCreateOptions();
        return () => {
            cancelled = true;
        };
    }, [showAddEquipment, createOptions, createOptionsLoading, getRoleDefaults, newEq.role]);

    const handleRoleChange = (role: HostRole) => {
        const defaults = getRoleDefaults(role);
        setNewEq((prev) => ({
            ...prev,
            role,
            monitor_via: defaults.monitor_via,
            group_name: defaults.group_name,
            template_name: defaults.template_name,
            port: defaults.port,
        }));
    };

    const loadData = useCallback(async () => {
        try {
            const [eqRes, connRes, alertRes] = await Promise.all([
                client.entities.equipment.query({ query: {}, limit: 50 }),
                client.entities.network_connections.query({ query: {}, limit: 50 }),
                client.entities.alerts.query({ query: {}, limit: 100 }),
            ]);
            const eqData = eqRes.data?.items || [];
            setEquipment(eqData);
            setConnections(connRes.data?.items || []);
            setAlerts((alertRes.data?.items || []).filter((a: Alert) => !a.is_resolved));
            // Initialize positions
            initPositions(eqData);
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

    const initPositions = (eqData: Equipment[]) => {
        const zones = buildLocationZones(eqData);
        setLocationZones(zones);

        const defaultPositions = buildDefaultPositionsByLocation(eqData, zones);
        const saved = localStorage.getItem(TOPOLOGY_POSITIONS_STORAGE_KEY);
        if (!saved) {
            setNodePositions(defaultPositions);
            savePositions(defaultPositions);
            return;
        }

        try {
            const parsed = JSON.parse(saved);
            const merged = new Map<number, NodePosition>();
            Object.entries(parsed).forEach(([k, v]) => {
                merged.set(Number(k), v as NodePosition);
            });

            eqData.forEach((eq) => {
                if (merged.has(eq.id)) return;
                const fallback = defaultPositions.get(eq.id);
                if (!fallback) return;
                merged.set(eq.id, fallback);
            });

            setNodePositions(merged);
            savePositions(merged);
        } catch {
            setNodePositions(defaultPositions);
            savePositions(defaultPositions);
        }
    };

    // Save positions to localStorage
    const savePositions = useCallback((positions: Map<number, NodePosition>) => {
        const obj: Record<number, NodePosition> = {};
        positions.forEach((v, k) => { obj[k] = v; });
        localStorage.setItem(TOPOLOGY_POSITIONS_STORAGE_KEY, JSON.stringify(obj));
    }, []);

    // --- Drag & Drop ---
    const getSVGPoint = (clientX: number, clientY: number) => {
        const svg = svgRef.current;
        if (!svg) return { x: 0, y: 0 };
        const pt = svg.createSVGPoint();
        pt.x = clientX;
        pt.y = clientY;
        const ctm = svg.getScreenCTM();
        if (!ctm) return { x: 0, y: 0 };
        const svgPt = pt.matrixTransform(ctm.inverse());
        return { x: svgPt.x, y: svgPt.y };
    };

    const handleMouseDown = (eqId: number, e: React.MouseEvent) => {
        e.stopPropagation();
        e.preventDefault();
        const svgPt = getSVGPoint(e.clientX, e.clientY);
        const pos = nodePositions.get(eqId);
        if (!pos) return;
        dragOffset.current = { dx: pos.x - svgPt.x, dy: pos.y - svgPt.y };
        setDraggingId(eqId);
    };

    const handleMouseMove = useCallback((e: React.MouseEvent) => {
        if (draggingId === null) return;
        const svgPt = getSVGPoint(e.clientX, e.clientY);
        const newX = Math.max(24, Math.min(TOPOLOGY_WIDTH - 24, svgPt.x + dragOffset.current.dx));
        const newY = Math.max(24, Math.min(TOPOLOGY_HEIGHT - 24, svgPt.y + dragOffset.current.dy));
        setNodePositions(prev => {
            const next = new Map(prev);
            next.set(draggingId, { x: newX, y: newY });
            return next;
        });
    }, [draggingId]);

    const handleMouseUp = useCallback(() => {
        if (draggingId !== null) {
            savePositions(nodePositions);
            setDraggingId(null);
        }
    }, [draggingId, nodePositions, savePositions]);

    // --- Connection click ---
    const handleConnectionClick = (conn: NetworkConnection, e: React.MouseEvent) => {
        e.stopPropagation();
        setSelectedConnection(conn);
        setEditConn({ connection_type: conn.connection_type, bandwidth_capacity: conn.bandwidth_capacity, status: conn.status });
        setShowEditConnection(true);
        setSelectedNode(null);
    };

    // --- Add Equipment ---
    const handleAddEquipment = async () => {
        const host = newEq.host.trim();
        const visibleName = newEq.name.trim() || host;
        const ipAddress = newEq.ip_address.trim();
        const dnsName = newEq.dns.trim();

        if (!host) { toast.error('Host name requis'); return; }
        if (!ipAddress && !dnsName) { toast.error('IP ou DNS requis'); return; }
        if (
            ipAddress
            && !/^(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}$/.test(ipAddress)
        ) {
            toast.error('Adresse IP invalide (ex: 192.168.1.50)');
            return;
        }

        try {
            const res = await client.entities.equipment.create({
                data: {
                    host,
                    name: visibleName,
                    ip_address: ipAddress,
                    dns: dnsName,
                    port: newEq.port.trim(),
                    monitor_via: newEq.monitor_via,
                    group_name: newEq.group_name.trim(),
                    template_name: newEq.template_name.trim(),
                    snmp_community: newEq.snmp_community.trim(),
                    location: newEq.location,
                    status: newEq.status,
                    role: newEq.role,
                    type: roleToEquipmentType(newEq.role),
                },
            });
            const created = res.data;
            if (created) {
                const updatedEquipment = [...equipment, created];
                setEquipment(updatedEquipment);
                initPositions(updatedEquipment);
                toast.success(`${created.name} ajoute`);
                setShowAddEquipment(false);
                setNewEq(DEFAULT_NEW_EQUIPMENT);
            }
        } catch (e) {
            const message = e instanceof Error ? e.message : 'Erreur lors de l\'ajout';
            toast.error(message);
        }
    };

    // --- Add Connection ---
    const handleAddConnection = async () => {
        if (!newConn.source_equipment_id || !newConn.target_equipment_id) { toast.error('Source et cible requis'); return; }
        if (newConn.source_equipment_id === newConn.target_equipment_id) { toast.error('Source et cible doivent etre differents'); return; }
        try {
            const res = await client.entities.network_connections.create({ data: newConn });
            if (res.data) {
                setConnections(prev => [...prev, res.data]);
                toast.success('Connexion ajoutee');
                setShowAddConnection(false);
                setNewConn(DEFAULT_NEW_CONNECTION);
            }
        } catch (e) {
            toast.error('Erreur lors de l\'ajout');
        }
    };

    // --- Edit Connection ---
    const handleEditConnection = async () => {
        if (!selectedConnection) return;
        try {
            await client.entities.network_connections.update({ id: String(selectedConnection.id), data: editConn });
            setConnections(prev => prev.map(c => c.id === selectedConnection.id ? { ...c, ...editConn } as NetworkConnection : c));
            toast.success('Connexion modifiee');
            setShowEditConnection(false);
            setSelectedConnection(null);
        } catch (e) {
            toast.error('Erreur lors de la modification');
        }
    };

    // --- Delete Connection ---
    const handleDeleteConnection = async () => {
        if (!selectedConnection) return;
        try {
            await client.entities.network_connections.delete({ id: String(selectedConnection.id) });
            setConnections(prev => prev.filter(c => c.id !== selectedConnection.id));
            toast.success('Connexion supprimee');
            setShowEditConnection(false);
            setSelectedConnection(null);
        } catch (e) {
            toast.error('Erreur lors de la suppression');
        }
    };

    const handleDeleteSelectedHost = async () => {
        if (!selectedNode) return;

        const confirmed = window.confirm(
            `Supprimer l'hote "${selectedNode.name}" de Zabbix et de la base locale ?`,
        );
        if (!confirmed) return;

        try {
            await client.entities.equipment.delete({ id: String(selectedNode.id) });
            setSelectedNode(null);
            await loadData();
            toast.success(`Hote ${selectedNode.name} supprime`);
        } catch (e) {
            console.error(e);
            toast.error('Erreur lors de la suppression du host');
        }
    };

    const getConnectionColor = (status: string) => {
        switch (status) {
            case 'active': return '#10B981';
            case 'degraded': return '#F59E0B';
            case 'down': return '#EF4444';
            default: return '#6B7280';
        }
    };

    const getNodeColor = (status: string) => {
        switch (status) {
            case 'online': return '#10B981';
            case 'warning': return '#F59E0B';
            case 'critical': return '#EF4444';
            case 'offline': return '#6B7280';
            default: return '#6B7280';
        }
    };

    // Alert counts per equipment
    const alertCountMap = new Map<number, { total: number; critical: number; warning: number }>();
    alerts.forEach(a => {
        const existing = alertCountMap.get(a.equipment_id) || { total: 0, critical: 0, warning: 0 };
        existing.total++;
        if (a.severity === 'critical') existing.critical++;
        if (a.severity === 'warning') existing.warning++;
        alertCountMap.set(a.equipment_id, existing);
    });

    const getEqById = (id: number) => equipment.find(e => e.id === id);

    if (loading) {
        return (
            <div className="flex items-center justify-center h-[80vh]">
                <div className="text-center">
                    <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500 mx-auto mb-4" />
                    <p className="text-gray-400">Chargement de la topologie...</p>
                </div>
            </div>
        );
    }

    return (
        <div className="space-y-6">
            <div className="flex items-center justify-between">
                <div>
                    <h1 className="text-2xl font-bold text-white">Topologie Reseau</h1>
                    <p className="text-gray-400 text-sm mt-1">Glissez-deposez les noeuds - Cliquez pour details - Cliquez sur une connexion pour modifier</p>
                </div>
                <div className="flex items-center gap-2">
                    <Button size="sm" className="bg-emerald-600 hover:bg-emerald-700 text-white" onClick={() => setShowAddEquipment(true)}>
                        <Plus className="w-4 h-4 mr-1" /> Equipement
                    </Button>
                    <Button size="sm" className="bg-blue-600 hover:bg-blue-700 text-white" onClick={() => setShowAddConnection(true)}>
                        <Link className="w-4 h-4 mr-1" /> Connexion
                    </Button>
                    <div className="border-l border-[#374151] h-6 mx-1" />
                    <Button variant="outline" size="sm" className="border-[#374151] text-gray-300 hover:bg-[#1F2937]" onClick={() => setZoom(z => Math.max(0.5, z - 0.1))}>
                        <ZoomOut className="w-4 h-4" />
                    </Button>
                    <span className="text-gray-400 text-sm w-12 text-center">{Math.round(zoom * 100)}%</span>
                    <Button variant="outline" size="sm" className="border-[#374151] text-gray-300 hover:bg-[#1F2937]" onClick={() => setZoom(z => Math.min(2, z + 0.1))}>
                        <ZoomIn className="w-4 h-4" />
                    </Button>
                    <Button variant="outline" size="sm" className="border-[#374151] text-gray-300 hover:bg-[#1F2937]" onClick={() => setZoom(1)}>
                        <Maximize2 className="w-4 h-4" />
                    </Button>
                </div>
            </div>

            {/* Legend */}
            <div className="flex flex-wrap gap-4 bg-[#111827] border border-[#374151] rounded-xl p-3">
                <div className="flex items-center gap-2 text-xs text-gray-400">
                    <div className="w-3 h-3 rounded-full bg-emerald-500" /> En ligne
                </div>
                <div className="flex items-center gap-2 text-xs text-gray-400">
                    <div className="w-3 h-3 rounded-full bg-amber-500" /> Avertissement
                </div>
                <div className="flex items-center gap-2 text-xs text-gray-400">
                    <div className="w-3 h-3 rounded-full bg-red-500" /> Critique
                </div>
                <div className="flex items-center gap-2 text-xs text-gray-400">
                    <div className="w-3 h-3 rounded-full bg-gray-500" /> Hors ligne
                </div>
                <div className="border-l border-[#374151] mx-2" />
                <div className="flex items-center gap-2 text-xs text-gray-400">
                    <div className="w-6 h-0.5 bg-emerald-500" /> Active
                </div>
                <div className="flex items-center gap-2 text-xs text-gray-400">
                    <div className="w-6 h-0.5 bg-amber-500" /> Degradee
                </div>
                <div className="flex items-center gap-2 text-xs text-gray-400">
                    <div className="w-6 h-0.5 bg-red-500" /> Coupee
                </div>
                <div className="border-l border-[#374151] mx-2" />
                <div className="flex items-center gap-2 text-xs text-gray-400">
                    Alerte sur noeud
                </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                {/* Topology Canvas */}
                <div className="lg:col-span-2 bg-[#111827] border border-[#374151] rounded-xl overflow-hidden" style={{ minHeight: 560 }}>
                    <svg
                        ref={svgRef}
                        viewBox={`0 0 ${TOPOLOGY_WIDTH} ${TOPOLOGY_HEIGHT}`}
                        className="w-full h-full"
                        style={{ transform: `scale(${zoom})`, transformOrigin: 'center' }}
                        onMouseMove={handleMouseMove}
                        onMouseUp={handleMouseUp}
                        onMouseLeave={handleMouseUp}
                        onClick={() => { setSelectedNode(null); setSelectedConnection(null); }}
                    >
                        <defs>
                            <filter id="glow">
                                <feGaussianBlur stdDeviation="3" result="coloredBlur" />
                                <feMerge>
                                    <feMergeNode in="coloredBlur" />
                                    <feMergeNode in="SourceGraphic" />
                                </feMerge>
                            </filter>
                            <filter id="alertGlow">
                                <feGaussianBlur stdDeviation="2" result="coloredBlur" />
                                <feMerge>
                                    <feMergeNode in="coloredBlur" />
                                    <feMergeNode in="SourceGraphic" />
                                </feMerge>
                            </filter>
                        </defs>

                        {/* Location zones */}
                        {locationZones.map((zone) => (
                            <g key={zone.key} className="pointer-events-none">
                                <rect
                                    x={zone.x}
                                    y={zone.y}
                                    width={zone.width}
                                    height={zone.height}
                                    rx={16}
                                    fill="#0F172A"
                                    stroke="#374151"
                                    strokeWidth={1}
                                    opacity={0.75}
                                />
                                <text
                                    x={zone.x + 12}
                                    y={zone.y + 22}
                                    fill="#93C5FD"
                                    fontSize="11"
                                    fontWeight="700"
                                >
                                    {zone.label}
                                </text>
                            </g>
                        ))}

                        {/* Connections */}
                        {connections.map(conn => {
                            const src = nodePositions.get(conn.source_equipment_id);
                            const tgt = nodePositions.get(conn.target_equipment_id);
                            if (!src || !tgt) return null;
                            const isSelected = selectedConnection?.id === conn.id;
                            const midX = (src.x + tgt.x) / 2;
                            const midY = (src.y + tgt.y) / 2;
                            const srcEq = getEqById(conn.source_equipment_id);
                            const tgtEq = getEqById(conn.target_equipment_id);
                            return (
                                <g key={conn.id}>
                                    {/* Clickable wider invisible line */}
                                    <line
                                        x1={src.x} y1={src.y} x2={tgt.x} y2={tgt.y}
                                        stroke="transparent" strokeWidth={12}
                                        className="cursor-pointer"
                                        onClick={(e) => handleConnectionClick(conn, e)}
                                    />
                                    {/* Visible line */}
                                    <line
                                        x1={src.x} y1={src.y} x2={tgt.x} y2={tgt.y}
                                        stroke={isSelected ? '#3B82F6' : getConnectionColor(conn.status)}
                                        strokeWidth={isSelected ? 3 : conn.status === 'down' ? 1 : 2}
                                        strokeDasharray={conn.status === 'degraded' ? '6,4' : conn.status === 'down' ? '3,3' : 'none'}
                                        opacity={conn.status === 'down' ? 0.4 : 0.7}
                                        className="pointer-events-none"
                                    />
                                    {/* Connection label at midpoint */}
                                    <rect x={midX - 28} y={midY - 8} width={56} height={16} rx={4} fill="#111827" opacity={0.85} className="pointer-events-none" />
                                    <text x={midX} y={midY + 3} textAnchor="middle" fill="#6B7280" fontSize="7" className="pointer-events-none">
                                        {conn.bandwidth_capacity}
                                    </text>
                                </g>
                            );
                        })}

                        {/* Nodes */}
                        {equipment.map(eq => {
                            const pos = nodePositions.get(eq.id);
                            if (!pos) return null;
                            const isSelected = selectedNode?.id === eq.id;
                            const color = getNodeColor(eq.status);
                            const isDragging = draggingId === eq.id;
                            const alertInfo = alertCountMap.get(eq.id);
                            return (
                                <g
                                    key={eq.id}
                                    onMouseDown={(e) => handleMouseDown(eq.id, e)}
                                    onClick={(e) => { e.stopPropagation(); if (!isDragging) setSelectedNode(eq); }}
                                    className={isDragging ? 'cursor-grabbing' : 'cursor-grab'}
                                >
                                    {/* Glow ring */}
                                    {isSelected && (
                                        <circle cx={pos.x} cy={pos.y} r={32} fill="none" stroke="#3B82F6" strokeWidth={2} opacity={0.6} filter="url(#glow)" />
                                    )}
                                    {/* Pulse for critical */}
                                    {(eq.status === 'critical' || eq.status === 'offline') && (
                                        <circle cx={pos.x} cy={pos.y} r={28} fill="none" stroke={color} strokeWidth={1} opacity={0.3}>
                                            <animate attributeName="r" from="28" to="40" dur="2s" repeatCount="indefinite" />
                                            <animate attributeName="opacity" from="0.3" to="0" dur="2s" repeatCount="indefinite" />
                                        </circle>
                                    )}
                                    {/* Node circle */}
                                    <circle cx={pos.x} cy={pos.y} r={24} fill="#1F2937" stroke={color} strokeWidth={isDragging ? 3 : 2} />
                                    {/* Icon */}
                                    <text x={pos.x} y={pos.y + 1} textAnchor="middle" dominantBaseline="central" fontSize="18">
                                        {getEquipmentIcon(eq.type)}
                                    </text>
                                    {/* Label - Name */}
                                    <text x={pos.x} y={pos.y + 38} textAnchor="middle" fill="#D1D5DB" fontSize="9" fontWeight="600">
                                        {eq.name}
                                    </text>
                                    {/* IP Address below name */}
                                    <text x={pos.x} y={pos.y + 49} textAnchor="middle" fill="#6B7280" fontSize="8" fontFamily="monospace">
                                        {eq.ip_address}
                                    </text>
                                    {/* Alert badge */}
                                    {alertInfo && alertInfo.total > 0 && (
                                        <>
                                            <circle
                                                cx={pos.x - 18} cy={pos.y - 18} r={10}
                                                fill={alertInfo.critical > 0 ? '#EF4444' : '#F59E0B'}
                                                stroke="#111827" strokeWidth={1.5}
                                                filter="url(#alertGlow)"
                                            />
                                            <text x={pos.x - 18} y={pos.y - 17} textAnchor="middle" dominantBaseline="central" fill="white" fontSize="8" fontWeight="bold">
                                                {alertInfo.total}
                                            </text>
                                            {/* Pulse on alert badge */}
                                            {alertInfo.critical > 0 && (
                                                <circle cx={pos.x - 18} cy={pos.y - 18} r={10} fill="none" stroke="#EF4444" strokeWidth={1}>
                                                    <animate attributeName="r" from="10" to="18" dur="1.5s" repeatCount="indefinite" />
                                                    <animate attributeName="opacity" from="0.6" to="0" dur="1.5s" repeatCount="indefinite" />
                                                </circle>
                                            )}
                                        </>
                                    )}
                                </g>
                            );
                        })}
                    </svg>
                </div>

                {/* Detail Panel */}
                <div className="bg-[#111827] border border-[#374151] rounded-xl p-5">
                    {selectedNode ? (
                        <div className="space-y-4">
                            <div className="flex items-center gap-3">
                                <span className="text-3xl">{getEquipmentIcon(selectedNode.type)}</span>
                                <div>
                                    <h3 className="text-white font-semibold text-lg">{selectedNode.name}</h3>
                                    <p className="text-gray-400 text-sm">{getEquipmentTypeLabel(selectedNode.type)}</p>
                                </div>
                            </div>
                            <div className={`inline-flex text-xs px-2.5 py-1 rounded-full border ${getStatusBg(selectedNode.status)}`}>
                                {selectedNode.status}
                            </div>
                            <div>
                                <Button
                                    variant="outline"
                                    size="sm"
                                    className="border-red-500/30 text-red-400 hover:bg-red-500/10"
                                    onClick={handleDeleteSelectedHost}
                                >
                                    <Trash2 className="w-4 h-4 mr-1" /> Supprimer host
                                </Button>
                            </div>

                            {/* Alert badges for this node */}
                            {alertCountMap.get(selectedNode.id) && (
                                <div className="bg-red-500/10 border border-red-500/20 rounded-lg p-3">
                                    <p className="text-red-400 text-xs font-semibold mb-1">Alertes actives: {alertCountMap.get(selectedNode.id)!.total}</p>
                                    <div className="flex gap-2">
                                        {alertCountMap.get(selectedNode.id)!.critical > 0 && (
                                            <span className="text-xs bg-red-500/20 text-red-400 px-2 py-0.5 rounded">{alertCountMap.get(selectedNode.id)!.critical} critiques</span>
                                        )}
                                        {alertCountMap.get(selectedNode.id)!.warning > 0 && (
                                            <span className="text-xs bg-amber-500/20 text-amber-400 px-2 py-0.5 rounded">{alertCountMap.get(selectedNode.id)!.warning} avertissements</span>
                                        )}
                                    </div>
                                </div>
                            )}

                            {/* Metrics */}
                            <div className="space-y-2">
                                {[
                                    { label: 'CPU', value: selectedNode.cpu_usage, unit: '%' },
                                    { label: 'Memoire', value: selectedNode.memory_usage, unit: '%' },
                                    { label: 'Bande passante', value: selectedNode.bandwidth_usage, unit: '%' },
                                    { label: 'Latence', value: selectedNode.latency, unit: 'ms' },
                                    { label: 'Perte paquets', value: selectedNode.packet_loss, unit: '%' },
                                ].map(m => (
                                    <div key={m.label} className="flex items-center justify-between">
                                        <span className="text-gray-400 text-sm">{m.label}</span>
                                        <div className="flex items-center gap-2">
                                            <div className="w-24 h-1.5 bg-[#374151] rounded-full overflow-hidden">
                                                <div
                                                    className="h-full rounded-full"
                                                    style={{
                                                        width: `${Math.min(m.value, 100)}%`,
                                                        backgroundColor: m.value > 80 ? '#EF4444' : m.value > 60 ? '#F59E0B' : '#10B981',
                                                    }}
                                                />
                                            </div>
                                            <span className="text-white text-sm font-medium w-16 text-right">{m.value}{m.unit}</span>
                                        </div>
                                    </div>
                                ))}
                            </div>

                            {/* Info */}
                            <div className="space-y-2 pt-2 border-t border-[#374151]">
                                <div className="flex justify-between text-sm">
                                    <span className="text-gray-400">IP</span>
                                    <span className="text-white font-mono">{selectedNode.ip_address}</span>
                                </div>
                                <div className="flex justify-between text-sm">
                                    <span className="text-gray-400">Emplacement</span>
                                    <span className="text-white text-right text-xs">{selectedNode.location}</span>
                                </div>
                                <div className="flex justify-between text-sm">
                                    <span className="text-gray-400">Firmware</span>
                                    <span className="text-white">{selectedNode.firmware_version}</span>
                                </div>
                            </div>

                            {/* Connections for this node */}
                            <div className="pt-2 border-t border-[#374151]">
                                <p className="text-gray-400 text-xs font-semibold mb-2">CONNEXIONS</p>
                                <div className="space-y-1">
                                    {connections.filter(c => c.source_equipment_id === selectedNode.id || c.target_equipment_id === selectedNode.id).map(c => {
                                        const otherId = c.source_equipment_id === selectedNode.id ? c.target_equipment_id : c.source_equipment_id;
                                        const other = getEqById(otherId);
                                        return (
                                            <div key={c.id} className="flex items-center justify-between bg-[#1F2937] rounded px-2 py-1.5">
                                                <span className="text-white text-xs">{other?.name || `#${otherId}`}</span>
                                                <div className="flex items-center gap-2">
                                                    <span className="text-gray-500 text-xs">{c.bandwidth_capacity}</span>
                                                    <div className="w-2 h-2 rounded-full" style={{ backgroundColor: getConnectionColor(c.status) }} />
                                                </div>
                                            </div>
                                        );
                                    })}
                                </div>
                            </div>
                        </div>
                    ) : (
                        <div className="flex flex-col items-center justify-center h-full text-center py-12">
                            <Info className="w-12 h-12 text-gray-600 mb-3" />
                            <p className="text-gray-400 text-sm">Cliquez sur un equipement pour voir ses details</p>
                            <p className="text-gray-500 text-xs mt-2">Glissez-deposez pour reorganiser</p>
                            <p className="text-gray-500 text-xs">Cliquez sur une connexion pour modifier</p>
                        </div>
                    )}
                </div>
            </div>

            {/* Add Equipment Modal */}
            <ModalOverlay open={showAddEquipment} onClose={() => setShowAddEquipment(false)} title="Ajouter un host (style Zabbix)">
                <div className="space-y-3">
                    <div>
                        <label className="text-gray-400 text-xs block mb-1">Host name (technique)</label>
                        <Input
                            value={newEq.host}
                            onChange={e => setNewEq(p => ({ ...p, host: e.target.value }))}
                            placeholder="ex: sw-core"
                            className="bg-[#1F2937] border-[#374151] text-white"
                        />
                    </div>
                    <div>
                        <label className="text-gray-400 text-xs block mb-1">Visible name</label>
                        <Input
                            value={newEq.name}
                            onChange={e => setNewEq(p => ({ ...p, name: e.target.value }))}
                            placeholder="ex: sw-core"
                            className="bg-[#1F2937] border-[#374151] text-white"
                        />
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                        <div>
                            <label className="text-gray-400 text-xs block mb-1">Role (tag role)</label>
                            <select
                                value={newEq.role}
                                onChange={e => handleRoleChange(e.target.value as HostRole)}
                                className="w-full bg-[#1F2937] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm"
                            >
                                <option value="switch">switch</option>
                                <option value="router">router</option>
                                <option value="server">server</option>
                                <option value="pc">pc</option>
                            </select>
                        </div>
                        <div>
                            <label className="text-gray-400 text-xs block mb-1">Monitor via</label>
                            <select
                                value={newEq.monitor_via}
                                onChange={e => setNewEq(p => ({ ...p, monitor_via: e.target.value as 'auto' | 'snmp' | 'agent' }))}
                                className="w-full bg-[#1F2937] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm"
                            >
                                <option value="auto">auto</option>
                                <option value="snmp">snmp</option>
                                <option value="agent">agent</option>
                            </select>
                        </div>
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                        <div>
                            <label className="text-gray-400 text-xs block mb-1">IP address</label>
                            <Input
                                value={newEq.ip_address}
                                onChange={e => setNewEq(p => ({ ...p, ip_address: e.target.value }))}
                                placeholder="ex: 192.168.1.50"
                                className="bg-[#1F2937] border-[#374151] text-white"
                            />
                        </div>
                        <div>
                            <label className="text-gray-400 text-xs block mb-1">DNS name</label>
                            <Input
                                value={newEq.dns}
                                onChange={e => setNewEq(p => ({ ...p, dns: e.target.value }))}
                                placeholder="optional"
                                className="bg-[#1F2937] border-[#374151] text-white"
                            />
                        </div>
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                        <div>
                            <label className="text-gray-400 text-xs block mb-1">Port</label>
                            <Input
                                value={newEq.port}
                                onChange={e => setNewEq(p => ({ ...p, port: e.target.value }))}
                                placeholder="161 / 10050"
                                className="bg-[#1F2937] border-[#374151] text-white"
                            />
                        </div>
                        <div>
                            <label className="text-gray-400 text-xs block mb-1">SNMP community</label>
                            <Input
                                value={newEq.snmp_community}
                                onChange={e => setNewEq(p => ({ ...p, snmp_community: e.target.value }))}
                                placeholder="public"
                                className="bg-[#1F2937] border-[#374151] text-white"
                            />
                        </div>
                    </div>
                    <div>
                        <label className="text-gray-400 text-xs block mb-1">Host group</label>
                        <Input
                            value={newEq.group_name}
                            onChange={e => setNewEq(p => ({ ...p, group_name: e.target.value }))}
                            placeholder="ex: Network/Switchers"
                            list="zabbix-host-groups"
                            className="bg-[#1F2937] border-[#374151] text-white"
                        />
                        <datalist id="zabbix-host-groups">
                            {(createOptions?.groups || []).map(group => (
                                <option key={group} value={group} />
                            ))}
                        </datalist>
                    </div>
                    <div>
                        <label className="text-gray-400 text-xs block mb-1">Template</label>
                        <Input
                            value={newEq.template_name}
                            onChange={e => setNewEq(p => ({ ...p, template_name: e.target.value }))}
                            placeholder="ex: Cisco IOS by SNMP"
                            list="zabbix-templates"
                            className="bg-[#1F2937] border-[#374151] text-white"
                        />
                        <datalist id="zabbix-templates">
                            {(createOptions?.templates || []).map(template => (
                                <option key={template} value={template} />
                            ))}
                        </datalist>
                    </div>
                    <div>
                        <label className="text-gray-400 text-xs block mb-1">Location (optionnel)</label>
                        <Input
                            value={newEq.location}
                            onChange={e => setNewEq(p => ({ ...p, location: e.target.value }))}
                            placeholder="ex: Salle Serveur A"
                            className="bg-[#1F2937] border-[#374151] text-white"
                        />
                    </div>
                    <Button className="w-full bg-emerald-600 hover:bg-emerald-700 text-white mt-2" onClick={handleAddEquipment}>
                        <Plus className="w-4 h-4 mr-1" /> Ajouter le host
                    </Button>
                    {createOptionsLoading && (
                        <p className="text-[11px] text-gray-500 text-center">
                            Chargement des groups/templates Zabbix en arriere-plan...
                        </p>
                    )}
                </div>
            </ModalOverlay>

            {/* Add Connection Modal */}
            <ModalOverlay open={showAddConnection} onClose={() => setShowAddConnection(false)} title="Ajouter une Connexion">
                <div className="space-y-3">
                    <div>
                        <label className="text-gray-400 text-xs block mb-1">Source</label>
                        <select value={newConn.source_equipment_id} onChange={e => setNewConn(p => ({ ...p, source_equipment_id: Number(e.target.value) }))} className="w-full bg-[#1F2937] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm">
                            <option value={0}>-- Selectionner --</option>
                            {equipment.map(eq => (
                                <option key={eq.id} value={eq.id}>{getEquipmentIcon(eq.type)} {eq.name} ({eq.ip_address})</option>
                            ))}
                        </select>
                    </div>
                    <div>
                        <label className="text-gray-400 text-xs block mb-1">Cible</label>
                        <select value={newConn.target_equipment_id} onChange={e => setNewConn(p => ({ ...p, target_equipment_id: Number(e.target.value) }))} className="w-full bg-[#1F2937] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm">
                            <option value={0}>-- Selectionner --</option>
                            {equipment.map(eq => (
                                <option key={eq.id} value={eq.id}>{getEquipmentIcon(eq.type)} {eq.name} ({eq.ip_address})</option>
                            ))}
                        </select>
                    </div>
                    <div>
                        <label className="text-gray-400 text-xs block mb-1">Type de connexion</label>
                        <select value={newConn.connection_type} onChange={e => setNewConn(p => ({ ...p, connection_type: e.target.value as NetworkConnection['connection_type'] }))} className="w-full bg-[#1F2937] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm">
                            <option value="ethernet">Ethernet</option>
                            <option value="fiber">Fibre</option>
                            <option value="wireless">Sans fil</option>
                        </select>
                    </div>
                    <div>
                        <label className="text-gray-400 text-xs block mb-1">Capacite bande passante</label>
                        <Input value={newConn.bandwidth_capacity} onChange={e => setNewConn(p => ({ ...p, bandwidth_capacity: e.target.value }))} placeholder="ex: 10Gbps" className="bg-[#1F2937] border-[#374151] text-white" />
                    </div>
                    <div>
                        <label className="text-gray-400 text-xs block mb-1">Statut</label>
                        <select value={newConn.status} onChange={e => setNewConn(p => ({ ...p, status: e.target.value as NetworkConnection['status'] }))} className="w-full bg-[#1F2937] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm">
                            <option value="active">Active</option>
                            <option value="degraded">Degradee</option>
                            <option value="down">Coupee</option>
                        </select>
                    </div>
                    <Button className="w-full bg-blue-600 hover:bg-blue-700 text-white mt-2" onClick={handleAddConnection}>
                        <Link className="w-4 h-4 mr-1" /> Ajouter la connexion
                    </Button>
                </div>
            </ModalOverlay>

            {/* Edit Connection Modal */}
            <ModalOverlay open={showEditConnection} onClose={() => { setShowEditConnection(false); setSelectedConnection(null); }} title="Modifier la Connexion">
                {selectedConnection && (
                    <div className="space-y-3">
                        <div className="bg-[#1F2937] rounded-lg p-3 text-sm">
                            <p className="text-gray-400 text-xs mb-1">Connexion entre:</p>
                            <p className="text-white">
                                {getEqById(selectedConnection.source_equipment_id)?.name || `#${selectedConnection.source_equipment_id}`}
                                {' -> '}
                                {getEqById(selectedConnection.target_equipment_id)?.name || `#${selectedConnection.target_equipment_id}`}
                            </p>
                            <p className="text-gray-500 text-xs mt-1">
                                {getEqById(selectedConnection.source_equipment_id)?.ip_address}
                                {' -> '}
                                {getEqById(selectedConnection.target_equipment_id)?.ip_address}
                            </p>
                        </div>
                        <div>
                            <label className="text-gray-400 text-xs block mb-1">Type de connexion</label>
                            <select value={editConn.connection_type} onChange={e => setEditConn(p => ({ ...p, connection_type: e.target.value as NetworkConnection['connection_type'] }))} className="w-full bg-[#1F2937] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm">
                                <option value="ethernet">Ethernet</option>
                                <option value="fiber">Fibre</option>
                                <option value="wireless">Sans fil</option>
                            </select>
                        </div>
                        <div>
                            <label className="text-gray-400 text-xs block mb-1">Capacite bande passante</label>
                            <Input value={editConn.bandwidth_capacity} onChange={e => setEditConn(p => ({ ...p, bandwidth_capacity: e.target.value }))} className="bg-[#1F2937] border-[#374151] text-white" />
                        </div>
                        <div>
                            <label className="text-gray-400 text-xs block mb-1">Statut</label>
                            <select value={editConn.status} onChange={e => setEditConn(p => ({ ...p, status: e.target.value as NetworkConnection['status'] }))} className="w-full bg-[#1F2937] border border-[#374151] text-gray-300 rounded-lg px-3 py-2 text-sm">
                                <option value="active">Active</option>
                                <option value="degraded">Degradee</option>
                                <option value="down">Coupee</option>
                            </select>
                        </div>
                        <div className="flex gap-2 mt-2">
                            <Button className="flex-1 bg-blue-600 hover:bg-blue-700 text-white" onClick={handleEditConnection}>
                                <Edit className="w-4 h-4 mr-1" /> Modifier
                            </Button>
                            <Button variant="outline" className="border-red-500/30 text-red-400 hover:bg-red-500/10" onClick={handleDeleteConnection}>
                                <Trash2 className="w-4 h-4 mr-1" /> Supprimer
                            </Button>
                        </div>
                    </div>
                )}
            </ModalOverlay>
        </div>
    );
}


