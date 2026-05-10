import json
import logging
import re
import time
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from models.host import Host
from models.host_group import HostGroup
from models.host_group_member import HostGroupMember
from models.host_interface import HostInterface
from models.host_template import HostTemplate
from models.item_latest_value import ItemLatestValue
from models.metric_history import MetricHistory
from models.template import Template
from models.topology_link import TopologyLink
from models.zabbix_problem import ZabbixProblem
from models.zabbix_item import ZabbixItem
from services.ingestion_filtering import (
    classify_host_role_with_source,
    extract_interface_name,
    infer_metric_family,
    is_network_device_role,
    select_meaningful_network_interfaces,
    should_keep_interface_item,
    should_keep_item,
)
from services.zabbix_client import ZabbixClient
from storage.database import SessionLocal

logger = logging.getLogger(__name__)

_NETIF_QUOTED_RE = re.compile(r'net\.if\.[^\[]+\["([^"]+)"\]', flags=re.IGNORECASE)
_NETIF_INDEX_RE = re.compile(r"net\.if\.[^\[]+\[(\d+)\]", flags=re.IGNORECASE)
_IFINDEX_TOKEN_RE = re.compile(r"\bif(?:_|\s*)index(?:\s*[:=]\s*|\s+)(\d{1,8})\b", flags=re.IGNORECASE)
_IFACE_TOKEN_RE = re.compile(
    r"\b(?:et|eth|gi|fa|te|ge|xe|se|po|port-channel|vlan|vl|lo|ens|eno|enp|bond)\d+(?:/\d+)*(?:\.\d+)?\b",
    flags=re.IGNORECASE,
)
_HOST_TOKEN_CLEAN_RE = re.compile(r"[^a-z0-9]+")
_HOST_PARENS_RE = re.compile(r"\(.*?\)")
_IFACE_SPACES_RE = re.compile(r"\s+")
_EXTERNAL_HOST_TOKENS = {"internet", "wan", "cloud"}
_INTERVAL_RE = re.compile(r"^\s*(\d+)\s*([smhdw]?)\s*$", flags=re.IGNORECASE)

_IF_STATUS_MAP = {
    1: "up",
    2: "down",
    3: "testing",
    4: "unknown",
    5: "dormant",
    6: "notPresent",
    7: "lowerLayerDown",
}

_IF_TYPE_MAP = {
    1: "other",
    6: "ethernetCsmacd",
    24: "softwareLoopback",
    53: "propVirtual",
    71: "ieee80211",
    131: "tunnel",
    135: "l2vlan",
    136: "l3ipvlan",
    161: "ieee8023adLag",
}

_FILTER_DEBUG_FILE = Path(__file__).resolve().parent.parent / "storage" / "ingestion_filter_debug.json"
_TOPOLOGY_SEED_FILE = Path(__file__).resolve().parent.parent / "storage" / "topology_seed.json"
_FILTER_DEBUG_LOCK = Lock()
_FILTER_DEBUG_REPORT: dict[str, Any] = {
    "status": "never_run",
    "started_at": None,
    "finished_at": None,
    "summary": {
        "hosts_total": 0,
        "total_items": 0,
        "kept": 0,
        "dropped_policy": 0,
        "dropped_duplicate": 0,
        "dropped_interface": 0,
        "created": 0,
        "updated": 0,
        "removed": 0,
        "duplicate_cleanup": 0,
        "groups_upserted": 0,
        "group_members_created": 0,
        "group_members_removed": 0,
        "templates_upserted": 0,
        "host_templates_created": 0,
        "host_templates_removed": 0,
    },
    "polling": {
        "tracked_items": 0,
        "ingested_points": 0,
    },
    "problems": {
        "hosts_checked": 0,
        "fetched_total": 0,
        "inserted": 0,
        "updated": 0,
        "resolved": 0,
        "active_total": 0,
        "fetch_errors": 0,
        "resolution_skipped": False,
    },
    "topology": {
        "seed_links": 0,
        "resolved_links": 0,
        "inserted": 0,
        "updated": 0,
        "deactivated": 0,
        "unresolved_links": 0,
        "external_hosts_created": 0,
        "external_interfaces_created": 0,
        "manual_interfaces_created": 0,
    },
    "hosts": [],
    "error": None,
}

_DEFAULT_TOPOLOGY_SEED: list[dict[str, Any]] = [
    {
        "src": {"host": "R1", "interface": "Fa0/0"},
        "dst": {"host": "IOU1", "interface": "e0/0"},
        "link_type": "ethernet",
    },
    {
        "src": {"host": "R1", "interface": "Fa1/0"},
        "dst": {"host": "INTERNET", "interface": "uplink"},
        "link_type": "wan",
    },
    {
        "src": {"host": "IOU1", "interface": "e0/3"},
        "dst": {"host": "IOU4", "interface": "e0/0"},
        "link_type": "ethernet",
    },
    {
        "src": {"host": "IOU1", "interface": "e1/0"},
        "dst": {"host": "Zabbix", "interface": "ens37"},
        "link_type": "management",
    },
    {
        "src": {"host": "IOU1", "interface": "e1/1"},
        "dst": {"host": "Ubuntu1", "interface": "eth0"},
        "link_type": "ethernet",
    },
    {
        "src": {"host": "IOU1", "interface": "e2/2"},
        "dst": {"host": "test", "interface": "eth0"},
        "link_type": "ethernet",
    },
    {
        "src": {"host": "IOU4", "interface": "e0/1"},
        "dst": {"host": "IOU5", "interface": "e0/0"},
        "link_type": "ethernet",
    },
    {
        "src": {"host": "IOU4", "interface": "e1/1"},
        "dst": {"host": "Ubuntu2", "interface": "eth0"},
        "link_type": "ethernet",
    },
    {
        "src": {"host": "IOU5", "interface": "e0/1"},
        "dst": {"host": "Ubuntu3", "interface": "eth0"},
        "link_type": "ethernet",
    },
]


def _set_filter_debug_report(payload: dict[str, Any]) -> None:
    with _FILTER_DEBUG_LOCK:
        _FILTER_DEBUG_REPORT.clear()
        _FILTER_DEBUG_REPORT.update(payload)

    try:
        _FILTER_DEBUG_FILE.parent.mkdir(parents=True, exist_ok=True)
        _FILTER_DEBUG_FILE.write_text(
            json.dumps(payload, ensure_ascii=True, separators=(",", ":")),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning("Failed to persist ingestion filter debug report: %s", exc)


def get_ingestion_filter_debug() -> dict[str, Any]:
    try:
        if _FILTER_DEBUG_FILE.exists():
            return json.loads(_FILTER_DEBUG_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Failed to read ingestion filter debug report file: %s", exc)

    with _FILTER_DEBUG_LOCK:
        return deepcopy(_FILTER_DEBUG_REPORT)


class IngestionService:
    def __init__(self):
        self.zabbix = ZabbixClient()
        try:
            self.zabbix.login()
        except Exception as e:
            logger.error("Zabbix login failed: %s", e)

    @staticmethod
    def _infer_monitor_tier(role: str) -> str:
        if role in {"switch", "router"}:
            return "deep"
        if role in {"server", "pc"}:
            return "light"
        return "safe-minimal"

    @staticmethod
    def _safe_int(value: Any) -> int | None:
        if value is None:
            return None
        try:
            return int(float(str(value).strip()))
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _parse_delay_to_seconds(value: Any) -> int | None:
        text = str(value or "").strip()
        if not text:
            return None

        match = _INTERVAL_RE.match(text)
        if not match:
            return None

        amount = int(match.group(1))
        unit = match.group(2).lower() or "s"
        multipliers = {
            "s": 1,
            "m": 60,
            "h": 3600,
            "d": 86400,
            "w": 604800,
        }
        return amount * multipliers.get(unit, 1)

    @staticmethod
    def _numeric_value_from_raw(raw_value: str, value_type: int) -> float | None:
        if raw_value is None:
            return None

        if value_type in {0, 3}:
            try:
                return float(raw_value)
            except (TypeError, ValueError):
                return None

        # Enums are often stored as numeric code in value_type=3
        try:
            return float(raw_value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _display_value_for_item(key: str, raw_value: str, value_type: int) -> str:
        key_norm = str(key or "").strip().lower()
        raw = str(raw_value or "")

        parsed_int = IngestionService._safe_int(raw)
        if parsed_int is not None:
            if (
                key_norm.startswith("net.if.status[")
                or key_norm.startswith("ifoperstatus[")
                or key_norm.startswith("net.if.adminstatus[")
                or key_norm.startswith("ifadminstatus[")
            ):
                label = _IF_STATUS_MAP.get(parsed_int)
                if label:
                    return f"{label} ({parsed_int})"
            if key_norm.startswith("net.if.type[") or key_norm.startswith("iftype["):
                label = _IF_TYPE_MAP.get(parsed_int)
                if label:
                    return f"{label} ({parsed_int})"

        if value_type in {0, 3}:
            try:
                numeric = float(raw)
                if float(numeric).is_integer():
                    return str(int(numeric))
                return str(numeric)
            except (TypeError, ValueError):
                return raw

        return raw

    @staticmethod
    def _extract_interface_index(item_key: str) -> str | None:
        match = re.search(r"\.(\d+)\]$", item_key or "")
        if match:
            return match.group(1)
        return None

    @staticmethod
    def _extract_description(item: dict[str, Any]) -> str | None:
        tags = item.get("tags") or []
        for tag in tags:
            if str(tag.get("tag") or "").strip().lower() == "description":
                value = str(tag.get("value") or "").strip()
                if value:
                    return value

        item_name = str(item.get("name") or "")
        # Example: Interface Gi0/1(INTERNET): Bits sent
        match = re.search(r"interface\s+[^\(\]:]+\(([^\)]*)\)", item_name, flags=re.IGNORECASE)
        if match:
            desc = match.group(1).strip()
            if desc:
                return desc

        return None

    @staticmethod
    def _clock_to_datetime(value: Any) -> datetime | None:
        epoch = IngestionService._safe_int(value)
        if epoch is None or epoch <= 0:
            return None
        try:
            return datetime.fromtimestamp(epoch, tz=timezone.utc)
        except (TypeError, ValueError, OSError):
            return None

    @staticmethod
    def _extract_problem_interface_candidates(problem: dict[str, Any]) -> tuple[set[str], set[str]]:
        """
        Extract interface-name and ifIndex candidates from a problem payload.
        This is best-effort only; unresolved mappings are kept with interface_id = NULL.
        """
        names: set[str] = set()
        if_indexes: set[str] = set()

        text_sources = [
            str(problem.get("name") or ""),
            str(problem.get("opdata") or ""),
        ]
        for tag in (problem.get("tags") or []):
            value = str(tag.get("value") or "").strip()
            if value:
                text_sources.append(value)

            tag_name = str(tag.get("tag") or "").strip().lower()
            if tag_name in {"interface", "ifname", "port"} and value:
                names.add(value.lower())
            if tag_name in {"ifindex", "snmpindex"}:
                parsed = IngestionService._safe_int(value)
                if parsed is not None:
                    if_indexes.add(str(parsed))

        for text in text_sources:
            if not text:
                continue
            normalized = text.strip()
            if not normalized:
                continue

            for match in _NETIF_QUOTED_RE.finditer(normalized):
                candidate = match.group(1).strip().lower()
                if candidate:
                    names.add(candidate)

            for match in _NETIF_INDEX_RE.finditer(normalized):
                idx = match.group(1).strip()
                if idx:
                    if_indexes.add(idx)

            for match in _IFINDEX_TOKEN_RE.finditer(normalized):
                idx = match.group(1).strip()
                if idx:
                    if_indexes.add(idx)

            for match in _IFACE_TOKEN_RE.finditer(normalized):
                candidate = match.group(0).strip().lower()
                if candidate:
                    names.add(candidate)

        return names, if_indexes

    def _resolve_problem_interface_id(
        self,
        problem: dict[str, Any],
        interface_id_by_name: dict[str, int],
        interface_id_by_ifindex: dict[str, int],
    ) -> int | None:
        names, if_indexes = self._extract_problem_interface_candidates(problem)

        for candidate in names:
            interface_id = interface_id_by_name.get(candidate)
            if interface_id is not None:
                return interface_id

        for idx in if_indexes:
            interface_id = interface_id_by_ifindex.get(idx)
            if interface_id is not None:
                return interface_id

        return None

    @staticmethod
    def _normalize_host_token(value: Any) -> str:
        raw = str(value or "").strip().lower()
        if not raw:
            return ""
        raw = _HOST_PARENS_RE.sub("", raw)
        return _HOST_TOKEN_CLEAN_RE.sub("", raw)

    @staticmethod
    def _normalize_interface_token(value: Any) -> str:
        raw = str(value or "").strip().lower()
        if not raw:
            return ""
        raw = raw.replace('"', "").replace("'", "")
        return _IFACE_SPACES_RE.sub("", raw)

    @staticmethod
    def _interface_aliases(value: Any) -> set[str]:
        token = IngestionService._normalize_interface_token(value)
        if not token:
            return set()

        aliases = {token}
        normalized = token

        prefix_replacements = (
            ("tengigabitethernet", "te"),
            ("gigabitethernet", "gi"),
            ("fastethernet", "fa"),
            ("port-channel", "po"),
            ("ethernet", "eth"),
        )
        for prefix, short in prefix_replacements:
            if normalized.startswith(prefix):
                aliases.add(short + normalized[len(prefix):])

        if re.match(r"^e\d", normalized):
            aliases.add("et" + normalized[1:])
        if re.match(r"^et\d", normalized):
            aliases.add("e" + normalized[2:])

        return {alias for alias in aliases if alias}

    def _load_topology_seed(self) -> list[dict[str, Any]]:
        try:
            if _TOPOLOGY_SEED_FILE.exists():
                payload = json.loads(_TOPOLOGY_SEED_FILE.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    links = payload.get("links")
                else:
                    links = payload

                if isinstance(links, list):
                    parsed = [entry for entry in links if isinstance(entry, dict)]
                    if parsed:
                        return parsed

                logger.warning(
                    "Topology seed file exists but is empty/invalid, falling back to defaults: %s",
                    _TOPOLOGY_SEED_FILE,
                )
        except Exception as exc:
            logger.warning("Failed to load topology seed file (%s): %s", _TOPOLOGY_SEED_FILE, exc)

        return deepcopy(_DEFAULT_TOPOLOGY_SEED)

    def _resolve_seed_host_id(
        self,
        host_hint: str,
        host_token_to_ids: dict[str, set[int]],
        hosts: list[Host],
    ) -> int | None:
        token = self._normalize_host_token(host_hint)
        if not token:
            return None

        exact_ids = sorted(host_token_to_ids.get(token, set()))
        if len(exact_ids) == 1:
            return exact_ids[0]
        if len(exact_ids) > 1:
            return None

        partial_ids: set[int] = set()
        for host in hosts:
            host_token = self._normalize_host_token(host.host)
            if token and (
                token in host_token
                or host_token in token
            ):
                partial_ids.add(host.id)

        if len(partial_ids) == 1:
            return next(iter(partial_ids))

        return None

    def _get_or_create_external_host(
        self,
        db: Session,
        host_hint: str,
        now_ts: datetime,
    ) -> tuple[Host, bool]:
        normalized = self._normalize_host_token(host_hint) or "external"
        host_key = f"manual:external:{normalized}"

        host = db.execute(
            select(Host).where(Host.host == host_key)
        ).scalar_one_or_none()
        if host is not None:
            host.last_seen_at = now_ts
            return host, False

        display_name = str(host_hint or "INTERNET").strip().upper() or "INTERNET"
        host = Host(
            host=host_key,
            role="unknown",
            monitor_tier="safe-minimal",
            vendor=display_name,
            last_seen_at=now_ts,
        )
        db.add(host)
        db.flush()
        return host, True

    def _resolve_interface_id_for_host(
        self,
        host_id: int,
        interface_hint: str,
        interface_lookup: dict[int, dict[str, int]],
    ) -> int | None:
        aliases = self._interface_aliases(interface_hint)
        if not aliases:
            return None

        per_host = interface_lookup.get(host_id, {})
        for alias in aliases:
            interface_id = per_host.get(alias)
            if interface_id is not None:
                return interface_id

        return None

    def _get_or_create_seed_interface(
        self,
        db: Session,
        host_id: int,
        interface_hint: str,
        interface_lookup: dict[int, dict[str, int]],
        now_ts: datetime,
    ) -> tuple[int, bool]:
        resolved = self._resolve_interface_id_for_host(
            host_id=host_id,
            interface_hint=interface_hint,
            interface_lookup=interface_lookup,
        )
        if resolved is not None:
            return resolved, False

        name = self._normalize_interface_token(interface_hint) or "uplink"
        row = HostInterface(
            host_id=host_id,
            name=name,
            display_name=name,
            enabled_for_monitoring=False,
            enabled_for_prediction=False,
            last_seen_at=now_ts,
        )
        db.add(row)
        db.flush()

        per_host = interface_lookup.setdefault(host_id, {})
        for alias in self._interface_aliases(name):
            per_host.setdefault(alias, row.id)
        return row.id, True

    def _sync_topology_links(self, db: Session) -> dict[str, int]:
        """
        Seed topology_links from explicit manual mapping only.
        No AI and no traffic inference.
        """
        seed = self._load_topology_seed()
        now_ts = datetime.now(timezone.utc)
        discovery_source = "manual_seed"

        hosts = db.execute(select(Host)).scalars().all()
        host_token_to_ids: dict[str, set[int]] = {}
        for host in hosts:
            for token in (
                self._normalize_host_token(host.host),
            ):
                if not token:
                    continue
                host_token_to_ids.setdefault(token, set()).add(host.id)

        interface_rows = db.execute(
            select(HostInterface.id, HostInterface.host_id, HostInterface.name)
        ).all()
        interface_lookup: dict[int, dict[str, int]] = {}
        for interface_id, host_id, interface_name in interface_rows:
            per_host = interface_lookup.setdefault(host_id, {})
            for alias in self._interface_aliases(interface_name):
                per_host.setdefault(alias, interface_id)

        existing_rows = db.execute(
            select(TopologyLink).where(TopologyLink.discovery_source == discovery_source)
        ).scalars().all()
        existing_by_pair: dict[tuple[int, int], TopologyLink] = {}
        for row in existing_rows:
            pair_key = tuple(sorted((row.src_interface_id, row.dst_interface_id)))
            existing_by_pair[pair_key] = row

        seed_links = 0
        unresolved_links = 0
        resolved_links = 0
        inserted = 0
        updated = 0
        deactivated = 0
        external_hosts_created = 0
        external_interfaces_created = 0
        manual_interfaces_created = 0
        target_pairs: set[tuple[int, int]] = set()

        for entry in seed:
            src = entry.get("src") or {}
            dst = entry.get("dst") or {}
            src_host_hint = str(src.get("host") or "").strip()
            src_interface_hint = str(src.get("interface") or "").strip()
            dst_host_hint = str(dst.get("host") or "").strip()
            dst_interface_hint = str(dst.get("interface") or "").strip()
            seed_links += 1

            src_token = self._normalize_host_token(src_host_hint)
            dst_token = self._normalize_host_token(dst_host_hint)

            src_host_id = self._resolve_seed_host_id(
                host_hint=src_host_hint,
                host_token_to_ids=host_token_to_ids,
                hosts=hosts,
            )
            dst_host_id = self._resolve_seed_host_id(
                host_hint=dst_host_hint,
                host_token_to_ids=host_token_to_ids,
                hosts=hosts,
            )

            if src_host_id is None and src_token in _EXTERNAL_HOST_TOKENS:
                ext_host, created = self._get_or_create_external_host(
                    db=db,
                    host_hint=src_host_hint or "INTERNET",
                    now_ts=now_ts,
                )
                src_host_id = ext_host.id
                hosts.append(ext_host)
                for token in (
                    self._normalize_host_token(ext_host.host),
                    src_token,
                ):
                    if token:
                        host_token_to_ids.setdefault(token, set()).add(ext_host.id)
                if created:
                    external_hosts_created += 1

            if dst_host_id is None and dst_token in _EXTERNAL_HOST_TOKENS:
                ext_host, created = self._get_or_create_external_host(
                    db=db,
                    host_hint=dst_host_hint or "INTERNET",
                    now_ts=now_ts,
                )
                dst_host_id = ext_host.id
                hosts.append(ext_host)
                for token in (
                    self._normalize_host_token(ext_host.host),
                    dst_token,
                ):
                    if token:
                        host_token_to_ids.setdefault(token, set()).add(ext_host.id)
                if created:
                    external_hosts_created += 1

            if src_host_id is None or dst_host_id is None:
                unresolved_links += 1
                logger.warning(
                    "Topology seed unresolved host(s): %s %s <-> %s %s",
                    src_host_hint,
                    src_interface_hint,
                    dst_host_hint,
                    dst_interface_hint,
                )
                continue

            src_interface_id = self._resolve_interface_id_for_host(
                host_id=src_host_id,
                interface_hint=src_interface_hint,
                interface_lookup=interface_lookup,
            )
            dst_interface_id = self._resolve_interface_id_for_host(
                host_id=dst_host_id,
                interface_hint=dst_interface_hint,
                interface_lookup=interface_lookup,
            )

            if src_interface_id is None and src_interface_hint:
                src_interface_id, created = self._get_or_create_seed_interface(
                    db=db,
                    host_id=src_host_id,
                    interface_hint=src_interface_hint,
                    interface_lookup=interface_lookup,
                    now_ts=now_ts,
                )
                if created:
                    manual_interfaces_created += 1
                    if src_token in _EXTERNAL_HOST_TOKENS:
                        external_interfaces_created += 1

            if dst_interface_id is None and dst_interface_hint:
                dst_interface_id, created = self._get_or_create_seed_interface(
                    db=db,
                    host_id=dst_host_id,
                    interface_hint=dst_interface_hint,
                    interface_lookup=interface_lookup,
                    now_ts=now_ts,
                )
                if created:
                    manual_interfaces_created += 1
                    if dst_token in _EXTERNAL_HOST_TOKENS:
                        external_interfaces_created += 1

            if src_interface_id is None or dst_interface_id is None:
                unresolved_links += 1
                logger.warning(
                    "Topology seed unresolved interface(s): %s %s <-> %s %s",
                    src_host_hint,
                    src_interface_hint,
                    dst_host_hint,
                    dst_interface_hint,
                )
                continue

            left = (src_host_id, src_interface_id)
            right = (dst_host_id, dst_interface_id)
            if left == right:
                unresolved_links += 1
                logger.warning(
                    "Topology seed self-link ignored: %s %s",
                    src_host_hint,
                    src_interface_hint,
                )
                continue

            if left > right:
                left, right = right, left

            pair_key = tuple(sorted((left[1], right[1])))
            if pair_key in target_pairs:
                continue
            target_pairs.add(pair_key)
            resolved_links += 1

            link_type = str(entry.get("link_type") or "ethernet").strip().lower() or "ethernet"
            row = existing_by_pair.get(pair_key)
            if row is None:
                db.add(
                    TopologyLink(
                        src_host_id=left[0],
                        src_interface_id=left[1],
                        dst_host_id=right[0],
                        dst_interface_id=right[1],
                        link_type=link_type,
                        discovery_source=discovery_source,
                        is_active=True,
                        first_seen_at=now_ts,
                        last_seen_at=now_ts,
                    )
                )
                inserted += 1
                continue

            changed = False
            if row.src_host_id != left[0]:
                row.src_host_id = left[0]
                changed = True
            if row.src_interface_id != left[1]:
                row.src_interface_id = left[1]
                changed = True
            if row.dst_host_id != right[0]:
                row.dst_host_id = right[0]
                changed = True
            if row.dst_interface_id != right[1]:
                row.dst_interface_id = right[1]
                changed = True
            if row.link_type != link_type:
                row.link_type = link_type
                changed = True
            if row.discovery_source != discovery_source:
                row.discovery_source = discovery_source
                changed = True
            if row.is_active is not True:
                row.is_active = True
                changed = True
            if row.first_seen_at is None:
                row.first_seen_at = now_ts
                changed = True
            if row.last_seen_at != now_ts:
                row.last_seen_at = now_ts
                changed = True

            if changed:
                updated += 1

        for pair_key, row in existing_by_pair.items():
            if pair_key in target_pairs:
                continue
            if row.is_active:
                row.is_active = False
                row.last_seen_at = now_ts
                deactivated += 1

        logger.info(
            (
                "Topology seed sync: seed_links=%d | resolved=%d | unresolved=%d | "
                "inserted=%d | updated=%d | deactivated=%d | external_hosts_created=%d | "
                "external_interfaces_created=%d | manual_interfaces_created=%d"
            ),
            seed_links,
            resolved_links,
            unresolved_links,
            inserted,
            updated,
            deactivated,
            external_hosts_created,
            external_interfaces_created,
            manual_interfaces_created,
        )

        return {
            "seed_links": seed_links,
            "resolved_links": resolved_links,
            "inserted": inserted,
            "updated": updated,
            "deactivated": deactivated,
            "unresolved_links": unresolved_links,
            "external_hosts_created": external_hosts_created,
            "external_interfaces_created": external_interfaces_created,
            "manual_interfaces_created": manual_interfaces_created,
        }

    @staticmethod
    def _item_identity_score(item: ZabbixItem) -> tuple[int, int, int, int]:
        has_interface = 1 if item.interface_id is not None else 0
        has_family = 1 if str(item.metric_family or "").strip() else 0
        sync_clock = int(item.last_sync_clock or 0)
        row_id = int(item.id or 0)
        return has_interface, has_family, sync_clock, row_id

    @staticmethod
    def _extract_host_tags(host_payload: dict[str, Any]) -> dict[str, str]:
        tags = host_payload.get("tags") or []
        out: dict[str, str] = {}

        for tag in tags:
            key = str(tag.get("tag") or "").strip().lower()
            value = str(tag.get("value") or "").strip()
            if not key or not value:
                continue
            if key not in out:
                out[key] = value

        return out

    @staticmethod
    def _extract_location_tag(tags: dict[str, str]) -> str | None:
        for key in ("location", "lacation", "site", "zone"):
            value = str(tags.get(key) or "").strip()
            if value:
                return value
        return None

    @staticmethod
    def _infer_template_category(template_name: str) -> str | None:
        normalized = str(template_name or "").strip().lower()
        if not normalized:
            return None

        if any(token in normalized for token in ("cisco", "network", "snmp", "router", "switch")):
            return "network"
        if any(token in normalized for token in ("linux", "windows", "server", "zabbix agent")):
            return "server"
        if any(token in normalized for token in ("pc", "client", "desktop", "laptop", "workstation")):
            return "pc"

        return None

    @staticmethod
    def _extract_host_groups(host_payload: dict[str, Any]) -> list[str]:
        groups_raw = host_payload.get("hostgroups") or host_payload.get("groups") or []
        extracted: set[str] = set()

        for group in groups_raw:
            group_name = str(group.get("name") or "").strip()
            if not group_name:
                continue
            extracted.add(group_name)

        return sorted(extracted, key=lambda name: name.lower())

    def _sync_host_groups_for_host(
        self,
        db: Session,
        host: Host,
        host_payload: dict[str, Any],
    ) -> dict[str, int]:
        groups = self._extract_host_groups(host_payload)
        if not groups:
            removed = db.execute(
                delete(HostGroupMember).where(HostGroupMember.host_id == host.id)
            ).rowcount or 0
            return {"groups_upserted": 0, "members_created": 0, "members_removed": int(removed)}

        existing_groups = db.execute(
            select(HostGroup).where(HostGroup.name.in_(groups))
        ).scalars().all()
        existing_by_name = {group.name: group for group in existing_groups}

        groups_upserted = 0
        target_group_db_ids: set[int] = set()

        for name in groups:
            group_row = existing_by_name.get(name)
            if group_row is None:
                group_row = HostGroup(
                    name=name,
                )
                db.add(group_row)
                db.flush()
                existing_by_name[name] = group_row
                groups_upserted += 1

            target_group_db_ids.add(group_row.id)

        existing_memberships = db.execute(
            select(HostGroupMember).where(HostGroupMember.host_id == host.id)
        ).scalars().all()
        existing_member_group_ids = {membership.group_id for membership in existing_memberships}

        members_created = 0
        for group_id in (target_group_db_ids - existing_member_group_ids):
            db.add(HostGroupMember(host_id=host.id, group_id=group_id))
            members_created += 1

        stale_group_ids = existing_member_group_ids - target_group_db_ids
        members_removed = 0
        if stale_group_ids:
            members_removed = db.execute(
                delete(HostGroupMember).where(
                    HostGroupMember.host_id == host.id,
                    HostGroupMember.group_id.in_(stale_group_ids),
                )
            ).rowcount or 0

        return {
            "groups_upserted": groups_upserted,
            "members_created": members_created,
            "members_removed": int(members_removed),
        }

    @staticmethod
    def _extract_templates(host_payload: dict[str, Any]) -> list[str]:
        templates_raw = host_payload.get("parentTemplates") or host_payload.get("templates") or []
        extracted: set[str] = set()

        for template in templates_raw:
            template_name = str(template.get("name") or "").strip()
            if not template_name:
                continue
            extracted.add(template_name)

        return sorted(extracted, key=lambda name: name.lower())

    def _sync_templates_for_host(
        self,
        db: Session,
        host: Host,
        host_payload: dict[str, Any],
    ) -> dict[str, int]:
        templates = self._extract_templates(host_payload)
        if not templates:
            removed = db.execute(
                delete(HostTemplate).where(HostTemplate.host_id == host.id)
            ).rowcount or 0
            return {
                "templates_upserted": 0,
                "host_templates_created": 0,
                "host_templates_removed": int(removed),
            }

        existing_templates = db.execute(
            select(Template).where(Template.name.in_(templates))
        ).scalars().all()
        existing_by_name = {template.name: template for template in existing_templates}

        templates_upserted = 0
        target_template_db_ids: set[int] = set()

        for name in templates:
            category = self._infer_template_category(name)

            template_row = existing_by_name.get(name)
            if template_row is None:
                template_row = Template(
                    name=name,
                    category=category,
                )
                db.add(template_row)
                db.flush()
                existing_by_name[name] = template_row
                templates_upserted += 1
            else:
                changed = False
                if template_row.category != category:
                    template_row.category = category
                    changed = True
                if changed:
                    templates_upserted += 1

            target_template_db_ids.add(template_row.id)

        existing_links = db.execute(
            select(HostTemplate).where(HostTemplate.host_id == host.id)
        ).scalars().all()
        existing_link_template_ids = {link.template_id for link in existing_links}

        host_templates_created = 0
        for template_id in (target_template_db_ids - existing_link_template_ids):
            db.add(HostTemplate(host_id=host.id, template_id=template_id))
            host_templates_created += 1

        stale_template_ids = existing_link_template_ids - target_template_db_ids
        host_templates_removed = 0
        if stale_template_ids:
            host_templates_removed = db.execute(
                delete(HostTemplate).where(
                    HostTemplate.host_id == host.id,
                    HostTemplate.template_id.in_(stale_template_ids),
                )
            ).rowcount or 0

        return {
            "templates_upserted": templates_upserted,
            "host_templates_created": host_templates_created,
            "host_templates_removed": int(host_templates_removed),
        }

    @staticmethod
    def _should_predict_item(role: str, metric_family: str) -> bool:
        if not is_network_device_role(role):
            return False

        return metric_family in {
            "interface_admin_status",
            "interface_oper_status",
            "interface_traffic_in",
            "interface_traffic_out",
            "interface_errors_in",
            "interface_errors_out",
            "interface_discards_in",
            "interface_discards_out",
            "interface_speed",
        }

    def _build_summary(self, host_reports: list[dict[str, Any]]) -> dict[str, int]:
        return {
            "hosts_total": len(host_reports),
            "total_items": sum(int(h.get("total_items", 0)) for h in host_reports),
            "kept": sum(int(h.get("kept", 0)) for h in host_reports),
            "dropped_policy": sum(int(h.get("dropped_policy", 0)) for h in host_reports),
            "dropped_duplicate": sum(int(h.get("dropped_duplicate", 0)) for h in host_reports),
            "dropped_interface": sum(int(h.get("dropped_interface", 0)) for h in host_reports),
            "created": sum(int(h.get("created", 0)) for h in host_reports),
            "updated": sum(int(h.get("updated", 0)) for h in host_reports),
            "removed": sum(int(h.get("removed", 0)) for h in host_reports),
            "duplicate_cleanup": sum(int(h.get("duplicate_cleanup", 0)) for h in host_reports),
            "groups_upserted": sum(int(h.get("groups_upserted", 0)) for h in host_reports),
            "group_members_created": sum(int(h.get("members_created", 0)) for h in host_reports),
            "group_members_removed": sum(int(h.get("members_removed", 0)) for h in host_reports),
            "templates_upserted": sum(int(h.get("templates_upserted", 0)) for h in host_reports),
            "host_templates_created": sum(int(h.get("host_templates_created", 0)) for h in host_reports),
            "host_templates_removed": sum(int(h.get("host_templates_removed", 0)) for h in host_reports),
        }

    def run_full_cycle(self):
        """Main entry point for the scheduler."""
        logger.info("Starting ingestion cycle...")
        started_at = datetime.now(timezone.utc).isoformat()
        db = SessionLocal()
        host_reports: list[dict[str, Any]] = []

        try:
            # 1. Sync Inventory (Hosts & role-filtered Items)
            host_reports = self.sync_inventory(db)

            # 2. Sync topology links from explicit manual seed
            topology = self._sync_topology_links(db)

            # 3. Poll Metrics (History)
            polling = self.poll_metrics(db)

            # 4. Sync Zabbix problems (raw, version-compatible)
            problems = self._sync_problems(db)

            db.commit()
            finished_at = datetime.now(timezone.utc).isoformat()
            summary = self._build_summary(host_reports)

            _set_filter_debug_report(
                {
                    "status": "success",
                    "started_at": started_at,
                    "finished_at": finished_at,
                    "summary": summary,
                    "polling": polling,
                    "problems": problems,
                    "topology": topology,
                    "hosts": host_reports,
                    "error": None,
                }
            )

            logger.info("Ingestion cycle completed successfully.")
        except Exception as e:
            db.rollback()
            finished_at = datetime.now(timezone.utc).isoformat()
            summary = self._build_summary(host_reports)

            _set_filter_debug_report(
                {
                    "status": "failed",
                    "started_at": started_at,
                    "finished_at": finished_at,
                    "summary": summary,
                    "polling": {
                        "tracked_items": 0,
                        "ingested_points": 0,
                    },
                    "problems": {
                        "hosts_checked": 0,
                        "fetched_total": 0,
                        "inserted": 0,
                        "updated": 0,
                        "resolved": 0,
                        "active_total": 0,
                        "fetch_errors": 0,
                        "resolution_skipped": False,
                    },
                    "topology": {
                        "seed_links": 0,
                        "resolved_links": 0,
                        "inserted": 0,
                        "updated": 0,
                        "deactivated": 0,
                        "unresolved_links": 0,
                        "external_hosts_created": 0,
                        "external_interfaces_created": 0,
                        "manual_interfaces_created": 0,
                    },
                    "hosts": host_reports,
                    "error": str(e),
                }
            )

            logger.error("Ingestion cycle failed: %s", e, exc_info=True)
            raise
        finally:
            db.close()

    def sync_inventory(self, db: Session) -> list[dict[str, Any]]:
        """Sync Zabbix hosts and role-filtered items to the local database."""
        logger.info("Syncing inventory from Zabbix...")
        z_hosts = self.zabbix.get_hosts()
        logger.info("Retrieved %d hosts from Zabbix.", len(z_hosts))

        host_reports: list[dict[str, Any]] = []
        active_host_keys: set[str] = set()

        for zh in z_hosts:
            host_id_z = str(zh["hostid"])
            technical_name = str(zh.get("host") or zh.get("name") or "").strip()
            if not technical_name:
                logger.warning("Skipping host payload without technical name: %s", zh)
                continue
            active_host_keys.add(technical_name)
            tags = self._extract_host_tags(zh)
            location = self._extract_location_tag(tags)
            interfaces = zh.get("interfaces") or []
            first_interface = interfaces[0] if interfaces else {}
            ip = first_interface.get("ip") or "0.0.0.0"
            dns = str(first_interface.get("dns") or "").strip() or None
            port = str(first_interface.get("port") or "").strip() or None

            role, role_source = classify_host_role_with_source(zh)
            monitor_tier = self._infer_monitor_tier(role)
            host_level_availability = self._safe_int(zh.get("available"))
            host_level_snmp_available = self._safe_int(zh.get("snmp_available"))

            agent_available = None
            snmp_available = host_level_snmp_available
            for iface in interfaces:
                iface_type = str(iface.get("type") or "").strip()
                iface_available = self._safe_int(iface.get("available"))
                if iface_available is None:
                    continue
                if iface_type == "1" and agent_available is None:
                    agent_available = iface_available
                if iface_type == "2" and snmp_available is None:
                    snmp_available = iface_available

            if agent_available is None:
                agent_available = host_level_availability
            availability = host_level_availability
            if availability is None:
                availability = agent_available if agent_available is not None else snmp_available

            now_ts = datetime.now(timezone.utc)

            # Upsert Host
            stmt = select(Host).where(Host.host == technical_name)
            host = db.execute(stmt).scalar_one_or_none()

            if not host:
                host = Host(
                    host=technical_name,
                    ip_address=ip,
                    dns=dns,
                    port=port,
                    role=role,
                    monitor_tier=monitor_tier,
                    vendor=tags.get("vendor"),
                    location=location,
                    availability=availability,
                    snmp_available=snmp_available,
                    agent_available=agent_available,
                    last_seen_at=now_ts,
                )
                db.add(host)
                db.flush()  # Get host.id
            else:
                host.host = technical_name
                host.ip_address = ip
                host.dns = dns
                host.port = port
                host.role = role
                host.monitor_tier = monitor_tier
                host.vendor = tags.get("vendor")
                host.location = location
                host.availability = availability
                host.snmp_available = snmp_available
                host.agent_available = agent_available
                host.last_seen_at = now_ts

            logger.info(
                "Host %s (%s) classified as role=%s source=%s",
                host.host,
                host_id_z,
                role,
                role_source,
            )

            group_stats = self._sync_host_groups_for_host(
                db=db,
                host=host,
                host_payload=zh,
            )
            template_stats = self._sync_templates_for_host(
                db=db,
                host=host,
                host_payload=zh,
            )

            # Sync role-filtered items for this host
            host_report = self._sync_items_for_host(
                db=db,
                host=host,
                zabbix_host_id=host_id_z,
                role=role,
                role_source=role_source,
                monitor_tier=monitor_tier,
            )
            host_report.update(group_stats)
            host_report.update(template_stats)
            host_reports.append(host_report)

        cleanup_result = self._cleanup_stale_hosts(
            db=db,
            active_host_keys=active_host_keys,
        )
        if cleanup_result["removed"] > 0:
            logger.info(
                "Stale-host cleanup removed %d hosts: %s",
                cleanup_result["removed"],
                ", ".join(cleanup_result["names"]),
            )

        return host_reports

    def _cleanup_stale_hosts(
        self,
        db: Session,
        active_host_keys: set[str],
    ) -> dict[str, Any]:
        """
        Inventory-mirror stale-host policy:
          - If Zabbix returns hosts, any local host absent from that list is stale.
          - Stale hosts and raw-dependent records are removed.
          - If Zabbix returns zero hosts, cleanup is skipped (safety guard).
        """
        if not active_host_keys:
            logger.warning(
                "Stale-host cleanup skipped: Zabbix returned zero hosts."
            )
            return {"removed": 0, "names": []}

        stale_hosts = db.execute(
            select(Host).where(
                ~Host.host.in_(active_host_keys),
                ~Host.host.like("manual:external:%"),
            )
        ).scalars().all()

        if not stale_hosts:
            return {"removed": 0, "names": []}

        stale_host_ids = [host.id for host in stale_hosts]
        stale_host_names = [host.host for host in stale_hosts]

        stale_item_ids = db.execute(
            select(ZabbixItem.id).where(ZabbixItem.host_id.in_(stale_host_ids))
        ).scalars().all()

        if stale_item_ids:
            db.execute(
                delete(MetricHistory).where(MetricHistory.item_id.in_(stale_item_ids))
            )

        db.execute(delete(ZabbixItem).where(ZabbixItem.host_id.in_(stale_host_ids)))
        db.execute(delete(HostInterface).where(HostInterface.host_id.in_(stale_host_ids)))
        db.execute(delete(ZabbixProblem).where(ZabbixProblem.host_id.in_(stale_host_ids)))
        db.execute(delete(Host).where(Host.id.in_(stale_host_ids)))

        return {"removed": len(stale_host_ids), "names": stale_host_names}

    def _sync_problems(self, db: Session) -> dict[str, int | bool]:
        """
        Version-compatible raw sync for zabbix_problems.
        Uses problem.get without unsupported parameters like selectHosts.
        """
        logger.info("Syncing active problems from Zabbix...")

        hosts = db.execute(select(Host)).scalars().all()
        zabbix_hosts = self.zabbix.get_hosts()
        zabbix_host_id_by_technical_name = {
            str(payload.get("host") or "").strip(): str(payload.get("hostid") or "").strip()
            for payload in zabbix_hosts
            if str(payload.get("host") or "").strip() and str(payload.get("hostid") or "").strip()
        }
        existing_rows = db.execute(select(ZabbixProblem)).scalars().all()
        existing_by_event = {
            str(row.zabbix_event_id): row
            for row in existing_rows
            if str(row.zabbix_event_id or "").strip()
        }

        now_ts = datetime.now(timezone.utc)
        hosts_checked = 0
        fetched_total = 0
        inserted = 0
        updated = 0
        resolved = 0
        fetch_errors = 0
        seen_active_event_ids: set[str] = set()
        fetched_host_ids: set[int] = set()

        for host in hosts:
            if str(host.host).startswith("manual:external:"):
                continue
            hosts_checked += 1

            zabbix_host_id = zabbix_host_id_by_technical_name.get(str(host.host))
            if not zabbix_host_id:
                fetch_errors += 1
                logger.warning(
                    "Problem sync skipped for host %s: no matching Zabbix hostid found.",
                    host.host,
                )
                continue

            try:
                problems = self.zabbix.get_active_problems(host_id=zabbix_host_id)
            except Exception as exc:
                fetch_errors += 1
                logger.error(
                    "Problem sync failed for host %s (%s): %s",
                    host.host,
                    zabbix_host_id,
                    exc,
                )
                continue
            else:
                fetched_host_ids.add(host.id)

            if not problems:
                continue

            interface_rows = db.execute(
                select(HostInterface.id, HostInterface.name, HostInterface.if_index).where(
                    HostInterface.host_id == host.id
                )
            ).all()
            interface_id_by_name = {
                str(name or "").strip().lower(): interface_id
                for interface_id, name, _if_index in interface_rows
                if str(name or "").strip()
            }
            interface_id_by_ifindex = {
                str(if_index): interface_id
                for interface_id, _name, if_index in interface_rows
                if if_index is not None and str(if_index).strip()
            }

            for problem in problems:
                event_id = str(problem.get("eventid") or "").strip()
                if not event_id:
                    continue

                fetched_total += 1

                trigger_id = str(
                    problem.get("objectid")
                    or problem.get("triggerid")
                    or ""
                ).strip() or None
                name = str(problem.get("name") or "").strip() or "(unnamed problem)"

                severity = self._safe_int(problem.get("severity"))
                if severity is None:
                    severity = 0

                acknowledged_int = self._safe_int(problem.get("acknowledged"))
                acknowledged = bool(acknowledged_int) if acknowledged_int is not None else False

                problem_clock = self._clock_to_datetime(problem.get("clock"))
                resolved_clock = self._clock_to_datetime(problem.get("r_clock"))
                r_event_id = self._safe_int(problem.get("r_eventid")) or 0
                status = "RESOLVED" if (resolved_clock is not None or r_event_id > 0) else "PROBLEM"
                if status == "PROBLEM":
                    seen_active_event_ids.add(event_id)

                interface_id = self._resolve_problem_interface_id(
                    problem=problem,
                    interface_id_by_name=interface_id_by_name,
                    interface_id_by_ifindex=interface_id_by_ifindex,
                )

                row = existing_by_event.get(event_id)
                if row is None:
                    row = ZabbixProblem(
                        host_id=host.id,
                        interface_id=interface_id,
                        zabbix_event_id=event_id,
                        zabbix_trigger_id=trigger_id,
                        name=name,
                        severity=severity,
                        status=status,
                        acknowledged=acknowledged,
                        problem_clock=problem_clock,
                        resolved_clock=resolved_clock,
                        collected_at=now_ts,
                    )
                    db.add(row)
                    existing_by_event[event_id] = row
                    inserted += 1
                    continue

                changed = False
                if row.host_id != host.id:
                    row.host_id = host.id
                    changed = True
                if row.interface_id != interface_id:
                    row.interface_id = interface_id
                    changed = True
                if row.zabbix_trigger_id != trigger_id:
                    row.zabbix_trigger_id = trigger_id
                    changed = True
                if row.name != name:
                    row.name = name
                    changed = True
                if row.severity != severity:
                    row.severity = severity
                    changed = True
                if row.status != status:
                    row.status = status
                    changed = True
                if row.acknowledged != acknowledged:
                    row.acknowledged = acknowledged
                    changed = True
                if row.problem_clock != problem_clock:
                    row.problem_clock = problem_clock
                    changed = True
                if row.resolved_clock != resolved_clock:
                    row.resolved_clock = resolved_clock
                    changed = True
                if row.collected_at != now_ts:
                    row.collected_at = now_ts
                    changed = True

                if changed:
                    updated += 1

        # SessionLocal uses autoflush=False, so we flush explicitly before SQL reads.
        db.flush()

        resolution_skipped = False
        if fetched_host_ids:
            open_rows = db.execute(
                select(ZabbixProblem).where(
                    ZabbixProblem.status == "PROBLEM",
                    ZabbixProblem.host_id.in_(fetched_host_ids),
                )
            ).scalars().all()
            for row in open_rows:
                if str(row.zabbix_event_id) in seen_active_event_ids:
                    continue
                row.status = "RESOLVED"
                if row.resolved_clock is None:
                    row.resolved_clock = now_ts
                row.collected_at = now_ts
                resolved += 1

            if fetch_errors > 0:
                logger.warning(
                    (
                        "Problem resolution partial pass: %d host fetch(es) failed; "
                        "resolved stale problems only for %d fetched host(s)."
                    ),
                    fetch_errors,
                    len(fetched_host_ids),
                )
        else:
            resolution_skipped = True
            logger.warning(
                "Problem resolution pass skipped: no host problem payload fetched.",
            )

        db.flush()
        active_total = (
            db.query(ZabbixProblem.id)
            .filter(ZabbixProblem.status == "PROBLEM")
            .count()
        )

        logger.info(
            (
                "Problems sync: hosts_checked=%d | fetched=%d | inserted=%d | "
                "updated=%d | resolved=%d | active_total=%d | fetch_errors=%d | "
                "resolution_skipped=%s"
            ),
            hosts_checked,
            fetched_total,
            inserted,
            updated,
            resolved,
            active_total,
            fetch_errors,
            resolution_skipped,
        )

        return {
            "hosts_checked": hosts_checked,
            "fetched_total": fetched_total,
            "inserted": inserted,
            "updated": updated,
            "resolved": resolved,
            "active_total": int(active_total),
            "fetch_errors": fetch_errors,
            "resolution_skipped": resolution_skipped,
        }

    def _prepare_filtered_items(
        self,
        items: list[dict[str, Any]],
        role: str,
    ) -> tuple[list[dict[str, Any]], dict[str, int]]:
        """Apply role policy, noise filtering, deduplication, and interface reduction."""
        stats = {
            "total": len(items),
            "dropped_policy": 0,
            "dropped_duplicate": 0,
            "dropped_interface": 0,
            "kept": 0,
        }

        filtered: list[dict[str, Any]] = []
        seen_keys: set[str] = set()

        for item in items:
            key = str(item.get("key_") or "").strip()
            if not key:
                stats["dropped_policy"] += 1
                continue

            if not should_keep_item(item, role):
                stats["dropped_policy"] += 1
                continue

            key_norm = key.lower()
            if key_norm in seen_keys:
                stats["dropped_duplicate"] += 1
                continue

            seen_keys.add(key_norm)
            filtered.append(item)

        if is_network_device_role(role):
            allowed_interfaces = select_meaningful_network_interfaces(filtered)
            reduced: list[dict[str, Any]] = []
            for item in filtered:
                if should_keep_interface_item(item, allowed_interfaces=allowed_interfaces):
                    reduced.append(item)
                else:
                    stats["dropped_interface"] += 1
            filtered = reduced
        else:
            reduced = []
            for item in filtered:
                if should_keep_interface_item(item):
                    reduced.append(item)
                else:
                    stats["dropped_interface"] += 1
            filtered = reduced

        stats["kept"] = len(filtered)
        return filtered, stats

    def _sync_host_interfaces(
        self,
        db: Session,
        host: Host,
        role: str,
        filtered_items: list[dict[str, Any]],
    ) -> tuple[dict[str, int], dict[str, int]]:
        existing_stmt = select(HostInterface).where(HostInterface.host_id == host.id)
        existing_rows = db.execute(existing_stmt).scalars().all()
        existing_by_name = {row.interface_name.lower(): row for row in existing_rows}

        profiles: dict[str, dict[str, Any]] = {}

        for item in filtered_items:
            key = str(item.get("key_") or "").strip()
            if not key:
                continue

            interface_name = extract_interface_name(item)
            if not interface_name:
                continue

            interface_name = interface_name.strip().lower()
            if not interface_name:
                continue

            profile = profiles.setdefault(
                interface_name,
                {
                    "interface_name": interface_name,
                    "interface_index": None,
                    "admin_status": None,
                    "oper_status": None,
                    "speed": None,
                    "interface_type": None,
                    "description": None,
                },
            )

            idx = self._extract_interface_index(key)
            if idx and not profile["interface_index"]:
                profile["interface_index"] = idx

            desc = self._extract_description(item)
            if desc and not profile["description"]:
                profile["description"] = desc

            key_norm = key.lower()
            last_value = item.get("lastvalue")

            if key_norm.startswith("net.if.adminstatus[") or key_norm.startswith("ifadminstatus["):
                parsed = self._safe_int(last_value)
                if parsed is not None:
                    profile["admin_status"] = parsed
            elif key_norm.startswith("net.if.status[") or key_norm.startswith("ifoperstatus["):
                parsed = self._safe_int(last_value)
                if parsed is not None:
                    profile["oper_status"] = parsed
            elif (
                key_norm.startswith("net.if.speed[")
                or key_norm.startswith("ifhighspeed[")
                or key_norm.startswith("ifspeed[")
            ):
                parsed = self._safe_int(last_value)
                if parsed is not None:
                    profile["speed"] = parsed
            elif key_norm.startswith("net.if.type[") or key_norm.startswith("iftype["):
                if last_value is not None:
                    val = str(last_value).strip()
                    if val:
                        profile["interface_type"] = val

        created = 0
        updated = 0
        seen_names: set[str] = set()
        enabled_for_prediction = is_network_device_role(role)
        now_ts = datetime.now(timezone.utc)

        for interface_name, profile in profiles.items():
            seen_names.add(interface_name)
            row = existing_by_name.get(interface_name)

            if row is None:
                row = HostInterface(
                    host_id=host.id,
                    interface_name=profile["interface_name"],
                    interface_index=profile["interface_index"],
                    display_name=profile["description"] or profile["interface_name"],
                    admin_status=profile["admin_status"],
                    oper_status=profile["oper_status"],
                    speed=profile["speed"],
                    interface_type=profile["interface_type"],
                    enabled_for_monitoring=True,
                    enabled_for_prediction=enabled_for_prediction,
                    description=profile["description"],
                    last_seen_at=now_ts,
                )
                db.add(row)
                created += 1
            else:
                row.interface_index = profile["interface_index"] or row.interface_index
                row.admin_status = profile["admin_status"] if profile["admin_status"] is not None else row.admin_status
                row.oper_status = profile["oper_status"] if profile["oper_status"] is not None else row.oper_status
                row.speed = profile["speed"] if profile["speed"] is not None else row.speed
                row.interface_type = profile["interface_type"] or row.interface_type
                row.enabled_for_monitoring = True
                row.enabled_for_prediction = enabled_for_prediction
                row.description = profile["description"] or row.description
                row.display_name = row.description or row.interface_name
                row.last_seen_at = now_ts
                updated += 1

        # Keep manual topology-only interfaces (enabled_for_monitoring=False).
        stale_ids = [
            row.id
            for name, row in existing_by_name.items()
            if name not in seen_names and bool(row.enabled_for_monitoring)
        ]
        removed = len(stale_ids)
        if stale_ids:
            db.execute(delete(HostInterface).where(HostInterface.id.in_(stale_ids)))

        stats = {
            "total": len(profiles),
            "created": created,
            "updated": updated,
            "removed": removed,
        }
        interface_id_by_name = {
            row.interface_name.lower(): row.id
            for row in db.execute(
                select(HostInterface).where(HostInterface.host_id == host.id)
            ).scalars().all()
        }
        return stats, interface_id_by_name

    def _sync_items_for_host(
        self,
        db: Session,
        host: Host,
        zabbix_host_id: str,
        role: str,
        role_source: str,
        monitor_tier: str,
    ) -> dict[str, Any]:
        """Retrieve host items from Zabbix, apply role-based filtering, and sync DB."""
        items = self.zabbix.get_items(zabbix_host_id)

        filtered_items, stats = self._prepare_filtered_items(items, role)

        interface_stats, interface_id_by_name = self._sync_host_interfaces(
            db=db,
            host=host,
            role=role,
            filtered_items=filtered_items,
        )

        existing_stmt = select(ZabbixItem).where(ZabbixItem.host_id == host.id)
        existing_items = db.execute(existing_stmt).scalars().all()

        existing_by_zabbix_id: dict[str, ZabbixItem] = {}
        duplicate_rows: list[ZabbixItem] = []
        for row in existing_items:
            z_item_id = str(row.zabbix_item_id)
            previous = existing_by_zabbix_id.get(z_item_id)
            if previous is None:
                existing_by_zabbix_id[z_item_id] = row
                continue

            if self._item_identity_score(row) > self._item_identity_score(previous):
                existing_by_zabbix_id[z_item_id] = row
                duplicate_rows.append(previous)
            else:
                duplicate_rows.append(row)

        duplicate_cleanup = 0
        if duplicate_rows:
            duplicate_ids = sorted({row.id for row in duplicate_rows})
            duplicate_cleanup = len(duplicate_ids)

            db.execute(
                delete(MetricHistory).where(MetricHistory.item_id.in_(duplicate_ids))
            )
            db.execute(
                delete(ZabbixItem).where(ZabbixItem.id.in_(duplicate_ids))
            )

        keep_ids: set[str] = set()
        created = 0
        updated = 0
        latest_seed_by_item: dict[str, dict[str, Any]] = {}

        for it in filtered_items:
            z_item_id = str(it.get("itemid"))
            if not z_item_id:
                continue

            keep_ids.add(z_item_id)
            key = str(it.get("key_") or "").strip()
            name = str(it.get("name") or key)
            metric_family = infer_metric_family(key)
            enabled_for_prediction = self._should_predict_item(role, metric_family)
            interface_name = extract_interface_name(it)
            interface_id = (
                interface_id_by_name.get(interface_name.strip().lower())
                if interface_name
                else None
            )

            try:
                value_type = int(it.get("value_type", 0))
            except (TypeError, ValueError):
                value_type = 0
            update_interval_sec = self._parse_delay_to_seconds(it.get("delay"))
            lastclock = self._safe_int(it.get("lastclock"))
            raw_lastvalue = str(it.get("lastvalue") or "")

            z_item = existing_by_zabbix_id.get(z_item_id)
            if not z_item:
                z_item = ZabbixItem(
                    host_id=host.id,
                    zabbix_item_id=z_item_id,
                    key_=key,
                    name=name,
                    interface_id=interface_id,
                    metric_family=metric_family,
                    value_type=value_type,
                    update_interval_sec=update_interval_sec,
                    enabled_for_monitoring=True,
                    enabled_for_prediction=enabled_for_prediction,
                    last_sync_clock=int(time.time()) - 3600,
                )
                db.add(z_item)
                created += 1
            else:
                z_item.key_ = key
                z_item.name = name
                z_item.interface_id = interface_id
                z_item.metric_family = metric_family
                z_item.value_type = value_type
                z_item.update_interval_sec = update_interval_sec
                z_item.enabled_for_monitoring = True
                z_item.enabled_for_prediction = enabled_for_prediction
                updated += 1

            if lastclock is not None and lastclock > 0:
                latest_seed_by_item[z_item_id] = {
                    "z_item": z_item,
                    "clock": lastclock,
                    "raw_value": raw_lastvalue,
                    "value_type": value_type,
                    "key": key,
                }

        if latest_seed_by_item:
            db.flush()
            seed_values: list[dict[str, Any]] = []
            for seed in latest_seed_by_item.values():
                item_ref: ZabbixItem = seed["z_item"]
                if item_ref.id is None:
                    continue

                raw_value = str(seed["raw_value"] or "")
                value_type = int(seed["value_type"] or 0)
                seed_values.append(
                    {
                        "item_id": int(item_ref.id),
                        "clock": int(seed["clock"]),
                        "numeric_value": self._numeric_value_from_raw(raw_value, value_type),
                        "raw_value_text": raw_value,
                        "display_value": self._display_value_for_item(
                            key=str(seed["key"] or ""),
                            raw_value=raw_value,
                            value_type=value_type,
                        ),
                        "value_type": value_type,
                        "collected_at": datetime.now(timezone.utc),
                    }
                )

            if seed_values:
                latest_seed_insert = pg_insert(ItemLatestValue.__table__).values(seed_values)
                latest_seed_insert = latest_seed_insert.on_conflict_do_update(
                    index_elements=["item_id"],
                    set_={
                        "clock": latest_seed_insert.excluded.clock,
                        "numeric_value": latest_seed_insert.excluded.numeric_value,
                        "raw_value_text": latest_seed_insert.excluded.raw_value_text,
                        "display_value": latest_seed_insert.excluded.display_value,
                        "value_type": latest_seed_insert.excluded.value_type,
                        "collected_at": latest_seed_insert.excluded.collected_at,
                        "updated_at": func.now(),
                    },
                    where=latest_seed_insert.excluded.clock >= ItemLatestValue.clock,
                )
                db.execute(latest_seed_insert)

        remove_items = [item for z_id, item in existing_by_zabbix_id.items() if z_id not in keep_ids]
        removed = len(remove_items)
        if remove_items:
            remove_item_ids = [item.id for item in remove_items]

            # 1) Delete dependent metric history first (integrity-safe even if FK
            # cascade is missing or differs across environments).
            db.execute(
                delete(MetricHistory).where(
                    MetricHistory.item_id.in_(remove_item_ids)
                )
            )

            # 2) Delete stale catalog items.
            db.execute(
                delete(ZabbixItem).where(
                    ZabbixItem.id.in_(remove_item_ids)
                )
            )

        logger.info(
            (
                "Host %s: role=%s (%s) | zabbix_items=%d | kept=%d "
                "| dropped_policy=%d | dropped_duplicate=%d | dropped_interface=%d "
                "| created=%d | updated=%d | removed=%d | duplicate_cleanup=%d | interfaces=%d"
            ),
            host.host,
            role,
            monitor_tier,
            stats["total"],
            stats["kept"],
            stats["dropped_policy"],
            stats["dropped_duplicate"],
            stats["dropped_interface"],
            created,
            updated,
            removed,
            duplicate_cleanup,
            interface_stats["total"],
        )

        return {
            "name": host.host,
            "host": host.host,
            "zabbix_host_id": zabbix_host_id,
            "role": role,
            "role_source": role_source,
            "monitor_tier": monitor_tier,
            "total_items": stats["total"],
            "kept": stats["kept"],
            "dropped_policy": stats["dropped_policy"],
            "dropped_duplicate": stats["dropped_duplicate"],
            "dropped_interface": stats["dropped_interface"],
            "created": created,
            "updated": updated,
            "removed": removed,
            "duplicate_cleanup": duplicate_cleanup,
            "interfaces_total": interface_stats["total"],
            "interfaces_created": interface_stats["created"],
            "interfaces_updated": interface_stats["updated"],
            "interfaces_removed": interface_stats["removed"],
        }

    def poll_metrics(self, db: Session) -> dict[str, int]:
        """Pull history for all tracked items since their last sync."""
        logger.info("Polling metrics history...")
        stmt = select(ZabbixItem)
        items = db.execute(stmt).scalars().all()

        total_points = 0
        now = int(time.time())
        batch_history: list[dict[str, Any]] = []
        batch_latest_by_item: dict[int, dict[str, Any]] = {}

        def flush_batches() -> None:
            nonlocal batch_history, batch_latest_by_item

            if batch_history:
                history_insert = pg_insert(MetricHistory.__table__).values(batch_history)
                history_insert = history_insert.on_conflict_do_nothing(
                    index_elements=["item_id", "clock"]
                )
                db.execute(history_insert)
                batch_history = []

            if batch_latest_by_item:
                latest_insert = pg_insert(ItemLatestValue.__table__).values(
                    list(batch_latest_by_item.values())
                )
                latest_insert = latest_insert.on_conflict_do_update(
                    index_elements=["item_id"],
                    set_={
                        "clock": latest_insert.excluded.clock,
                        "numeric_value": latest_insert.excluded.numeric_value,
                        "raw_value_text": latest_insert.excluded.raw_value_text,
                        "display_value": latest_insert.excluded.display_value,
                        "value_type": latest_insert.excluded.value_type,
                        "collected_at": latest_insert.excluded.collected_at,
                        "updated_at": func.now(),
                    },
                    where=latest_insert.excluded.clock >= ItemLatestValue.clock,
                )
                db.execute(latest_insert)
                batch_latest_by_item = {}

        for item in items:
            if now - item.last_sync_clock < 30:
                continue

            history = self.zabbix.get_history(
                item_id=item.zabbix_item_id,
                value_type=item.value_type,
                time_from=item.last_sync_clock + 1,
                time_till=now,
                limit=1000,
            )

            if not history:
                continue

            max_clock = item.last_sync_clock
            for point in history:
                clock = self._safe_int(point.get("clock"))
                if clock is None:
                    continue

                raw_value = str(point.get("value") or "")
                numeric_value = self._numeric_value_from_raw(raw_value, int(item.value_type or 0))
                display_value = self._display_value_for_item(
                    key=item.key_,
                    raw_value=raw_value,
                    value_type=int(item.value_type or 0),
                )
                collected_at = datetime.now(timezone.utc)

                batch_history.append(
                    {
                        "item_id": item.id,
                        "clock": clock,
                        "numeric_value": numeric_value,
                        "raw_value_text": raw_value,
                        "display_value": display_value,
                        "value_type": int(item.value_type or 0),
                        "collected_at": collected_at,
                    }
                )
                latest_candidate = {
                    "item_id": item.id,
                    "clock": clock,
                    "numeric_value": numeric_value,
                    "raw_value_text": raw_value,
                    "display_value": display_value,
                    "value_type": int(item.value_type or 0),
                    "collected_at": collected_at,
                }
                existing_latest = batch_latest_by_item.get(item.id)
                if existing_latest is None or int(clock) >= int(existing_latest["clock"]):
                    batch_latest_by_item[item.id] = latest_candidate

                if clock > max_clock:
                    max_clock = clock
                total_points += 1

                # Performance optimization: batch flush.
                if len(batch_history) >= 500:
                    flush_batches()
                    db.flush()

            item.last_sync_clock = max_clock

        flush_batches()

        logger.info("Ingested %d new metric points (with batching).", total_points)
        return {
            "tracked_items": len(items),
            "ingested_points": total_points,
        }
