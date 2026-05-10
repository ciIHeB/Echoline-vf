from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import re
import time

from sqlalchemy import func
from sqlalchemy.orm import Session, aliased

from storage.database import SessionLocal
from models.host import Host
from models.host_interface import HostInterface
from models.item_latest_value import ItemLatestValue
from models.zabbix_item import ZabbixItem
from models.metric_history import MetricHistory
from models.topology_link import TopologyLink
from models.zabbix_problem import ZabbixProblem


class RawQueryService:
    def __init__(self) -> None:
        self.db: Session = SessionLocal()

    def close(self) -> None:
        self.db.close()

    def _host_item_counts(self) -> dict[int, int]:
        rows = (
            self.db.query(ZabbixItem.host_id, func.count(ZabbixItem.id))
            .group_by(ZabbixItem.host_id)
            .all()
        )
        return {host_id: count for host_id, count in rows}

    def _host_history_counts(self) -> dict[int, int]:
        rows = (
            self.db.query(ZabbixItem.host_id, func.count(MetricHistory.id))
            .join(MetricHistory, MetricHistory.item_id == ZabbixItem.id)
            .group_by(ZabbixItem.host_id)
            .all()
        )
        return {host_id: count for host_id, count in rows}

    def _host_last_clock(self) -> dict[int, int]:
        rows = (
            self.db.query(ZabbixItem.host_id, func.max(MetricHistory.clock))
            .join(MetricHistory, MetricHistory.item_id == ZabbixItem.id)
            .group_by(ZabbixItem.host_id)
            .all()
        )
        return {host_id: int(last_clock) for host_id, last_clock in rows if last_clock is not None}

    def _host_problem_counts(self) -> dict[int, int]:
        rows = (
            self.db.query(ZabbixProblem.host_id, func.count(ZabbixProblem.id))
            .filter(ZabbixProblem.status == "PROBLEM")
            .group_by(ZabbixProblem.host_id)
            .all()
        )
        return {host_id: count for host_id, count in rows}

    def _host_problem_max_rank(self) -> dict[int, int]:
        rows = (
            self.db.query(
                ZabbixProblem.host_id,
                ZabbixProblem.name,
                ZabbixProblem.severity,
            )
            .filter(ZabbixProblem.status == "PROBLEM")
            .all()
        )
        out: dict[int, int] = {}
        for host_id, name, severity in rows:
            rank = self._problem_semantic_rank(name=name, severity=severity)
            previous = out.get(int(host_id), 0)
            if rank > previous:
                out[int(host_id)] = rank
        return out

    def _non_external_hosts_query(self):
        return self.db.query(Host).filter(~Host.host.like("manual:external:%"))

    @staticmethod
    def _is_item_stale(latest_clock: int | None, update_interval_sec: int | None) -> bool:
        if latest_clock is None:
            return True

        now = int(time.time())
        interval = int(update_interval_sec) if update_interval_sec and update_interval_sec > 0 else 300
        stale_after = max(interval * 2, 60)
        return now - int(latest_clock) > stale_after

    @staticmethod
    def _is_host_down(
        role: str | None,
        availability: int | None,
        snmp_available: int | None,
        agent_available: int | None,
    ) -> bool:
        def is_not_available(value: int | None) -> bool:
            # Zabbix availability convention:
            #   1 = available
            #   0 = unknown
            #   2 = unavailable
            # For runtime safety, anything different from 1 is treated as not-available.
            return value is not None and int(value) != 1

        role_l = (role or "").strip().lower()

        if role_l in {"switch", "router"}:
            if is_not_available(snmp_available):
                return True
            return is_not_available(availability)

        if role_l in {"server", "pc"}:
            if is_not_available(agent_available):
                return True
            return is_not_available(availability)

        return is_not_available(availability)

    @staticmethod
    def _host_availability_state(
        availability: int | None,
        snmp_available: int | None,
        agent_available: int | None,
    ) -> str:
        values = [snmp_available, agent_available, availability]
        filtered = [int(v) for v in values if v is not None]
        if any(v == 2 for v in filtered):
            return "down"
        if any(v == 1 for v in filtered):
            return "up"
        return "unknown"

    @staticmethod
    def _problem_semantic_rank(name: str | None, severity: int | None) -> int:
        text = str(name or "").strip().lower()
        critical_keywords = (
            "zabbix agent is not available",
            "unavailable by icmp",
            "host is down",
            "link down",
            "interface down",
            "packet loss",
            "high icmp ping loss",
            "snmp unavailable",
            "unavailable by snmp",
        )
        warning_keywords = (
            "half-duplex",
            "high error rate",
            "response time",
            "latency",
            "restarted (uptime < 10m)",
        )
        if any(keyword in text for keyword in critical_keywords):
            return 4
        if any(keyword in text for keyword in warning_keywords):
            return 2

        numeric = int(severity or 0)
        if numeric >= 4:
            return 4
        if numeric >= 2:
            return 2
        return 1

    @staticmethod
    def _normalize_problem_signature(problem_name: str | None) -> str:
        text = str(problem_name or "").lower()
        text = re.sub(
            r"\b(?:et|eth|gi|fa|te|ge|xe|se|po|port-channel|vlan|vl|lo|ens|eno|enp|bond)\d+(?:/\d+)*(?:\.\d+)?(?:\([^)]+\))?\b",
            "<iface>",
            text,
        )
        text = re.sub(r"\bto_[a-z0-9_-]+\b", "<peer>", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    @staticmethod
    def _stable_signature_id(value: str) -> int:
        digest = hashlib.sha1(value.encode("utf-8")).hexdigest()
        return int(digest[:8], 16) or 1

    @staticmethod
    def _rank_to_alert_severity(rank: int) -> str:
        if int(rank or 0) >= 4:
            return "critical"
        if int(rank or 0) >= 2:
            return "warning"
        return "info"

    def get_alerts_summary(
        self,
        host_id: int | None = None,
        status: str | None = "PROBLEM",
        dedup_window_seconds: int = 900,
    ) -> dict:
        query = (
            self.db.query(
                ZabbixProblem.host_id,
                ZabbixProblem.name,
                ZabbixProblem.severity,
                ZabbixProblem.status,
                ZabbixProblem.problem_clock,
            )
            .join(Host, Host.id == ZabbixProblem.host_id)
            .filter(~Host.host.like("manual:external:%"))
        )

        if host_id is not None:
            query = query.filter(ZabbixProblem.host_id == host_id)

        status_filter = (str(status).strip().upper() if status is not None else "")
        if status_filter:
            query = query.filter(func.upper(ZabbixProblem.status) == status_filter)

        rows = (
            query.order_by(ZabbixProblem.problem_clock.desc(), ZabbixProblem.id.desc())
            .all()
        )

        grouped: dict[str, dict] = {}
        window = max(60, int(dedup_window_seconds or 900))
        for row_host_id, row_name, row_severity, row_status, row_problem_clock in rows:
            host_id_value = int(row_host_id)
            problem_clock_epoch = (
                int(row_problem_clock.timestamp())
                if row_problem_clock is not None
                else 0
            )
            time_bucket = problem_clock_epoch // window if problem_clock_epoch else 0
            semantic_rank = self._problem_semantic_rank(row_name, row_severity)
            normalized_name = self._normalize_problem_signature(row_name)
            signature = (
                f"{host_id_value}|{str(row_status or '').upper()}|"
                f"{semantic_rank}|{normalized_name}|{time_bucket}"
            )
            existing = grouped.get(signature)
            if existing is None:
                grouped[signature] = {
                    "host_id": host_id_value,
                    "semantic_rank": semantic_rank,
                    "occurrence_count": 1,
                }
                continue

            existing["occurrence_count"] += 1
            if semantic_rank > int(existing.get("semantic_rank") or 0):
                existing["semantic_rank"] = semantic_rank

        critical_count = 0
        warning_count = 0
        info_count = 0
        occurrences_total = 0
        affected_host_ids: set[int] = set()

        for grouped_row in grouped.values():
            severity = self._rank_to_alert_severity(int(grouped_row.get("semantic_rank") or 0))
            if severity == "critical":
                critical_count += 1
            elif severity == "warning":
                warning_count += 1
            else:
                info_count += 1

            occurrences_total += int(grouped_row.get("occurrence_count") or 0)
            affected_host_ids.add(int(grouped_row.get("host_id") or 0))

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "dedup_window_seconds": window,
            "filters": {
                "host_id": host_id,
                "status": status_filter or None,
            },
            "totals": {
                "alerts": len(grouped),
                "critical": critical_count,
                "warning": warning_count,
                "info": info_count,
                "occurrences": occurrences_total,
            },
            "hosts": {
                "affected": len(affected_host_ids),
            },
        }

    def list_hosts(self) -> list[dict]:
        hosts = self._non_external_hosts_query().order_by(Host.id.asc()).all()
        item_counts = self._host_item_counts()
        history_counts = self._host_history_counts()
        last_clocks = self._host_last_clock()
        open_problem_counts = self._host_problem_counts()
        open_problem_max_rank = self._host_problem_max_rank()
        now_sec = int(time.time())

        results: list[dict] = []
        for host in hosts:
            latest_metric_clock = last_clocks.get(host.id)
            stale = (latest_metric_clock is None) or (now_sec - int(latest_metric_clock) > 15 * 60)
            availability_state = self._host_availability_state(
                availability=host.availability,
                snmp_available=host.snmp_available,
                agent_available=host.agent_available,
            )
            max_rank = int(open_problem_max_rank.get(host.id, 0))

            runtime_status = "online"
            if availability_state == "down" or (stale and availability_state != "up"):
                runtime_status = "offline"
            elif max_rank >= 4:
                runtime_status = "critical"
            elif max_rank >= 2:
                runtime_status = "warning"
            elif stale:
                runtime_status = "offline"

            results.append(
                {
                    "id": host.id,
                    "host": host.host,
                    "name": host.host,
                    "ip_address": host.ip_address,
                    "dns": host.dns,
                    "port": host.port,
                    "role": host.role,
                    "monitor_tier": host.monitor_tier,
                    "vendor": host.vendor,
                    "location": host.location,
                    "availability": host.availability,
                    "snmp_available": host.snmp_available,
                    "agent_available": host.agent_available,
                    "last_seen_at": str(host.last_seen_at) if host.last_seen_at else None,
                    "items_count": item_counts.get(host.id, 0),
                    "history_points_count": history_counts.get(host.id, 0),
                    "open_problems_count": open_problem_counts.get(host.id, 0),
                    "open_problem_max_rank": max_rank,
                    "runtime_status": runtime_status,
                    "latest_metric_clock": latest_metric_clock,
                }
            )
        return results

    def get_host_by_id(self, host_id: int) -> dict | None:
        host = self.db.query(Host).filter(Host.id == host_id).first()
        if host is None:
            return None

        item_count = (
            self.db.query(func.count(ZabbixItem.id))
            .filter(ZabbixItem.host_id == host.id)
            .scalar()
            or 0
        )
        history_count = (
            self.db.query(func.count(MetricHistory.id))
            .join(ZabbixItem, ZabbixItem.id == MetricHistory.item_id)
            .filter(ZabbixItem.host_id == host.id)
            .scalar()
            or 0
        )
        latest_metric_clock = (
            self.db.query(func.max(MetricHistory.clock))
            .join(ZabbixItem, ZabbixItem.id == MetricHistory.item_id)
            .filter(ZabbixItem.host_id == host.id)
            .scalar()
        )
        open_problem_count = (
            self.db.query(func.count(ZabbixProblem.id))
            .filter(ZabbixProblem.host_id == host.id, ZabbixProblem.status == "PROBLEM")
            .scalar()
            or 0
        )
        open_problem_rows = (
            self.db.query(ZabbixProblem.name, ZabbixProblem.severity)
            .filter(ZabbixProblem.host_id == host.id, ZabbixProblem.status == "PROBLEM")
            .all()
        )
        max_rank = 0
        for problem_name, problem_severity in open_problem_rows:
            max_rank = max(max_rank, self._problem_semantic_rank(problem_name, problem_severity))

        latest_metric_clock_value = int(latest_metric_clock) if latest_metric_clock is not None else None
        now_sec = int(time.time())
        stale = (latest_metric_clock_value is None) or (now_sec - latest_metric_clock_value > 15 * 60)
        availability_state = self._host_availability_state(
            availability=host.availability,
            snmp_available=host.snmp_available,
            agent_available=host.agent_available,
        )

        runtime_status = "online"
        if availability_state == "down" or (stale and availability_state != "up"):
            runtime_status = "offline"
        elif max_rank >= 4:
            runtime_status = "critical"
        elif max_rank >= 2:
            runtime_status = "warning"
        elif stale:
            runtime_status = "offline"

        return {
            "id": host.id,
            "host": host.host,
            "name": host.host,
            "ip_address": host.ip_address,
            "dns": host.dns,
            "port": host.port,
            "role": host.role,
            "monitor_tier": host.monitor_tier,
            "vendor": host.vendor,
            "location": host.location,
            "availability": host.availability,
            "snmp_available": host.snmp_available,
            "agent_available": host.agent_available,
            "last_seen_at": str(host.last_seen_at) if host.last_seen_at else None,
            "items_count": item_count,
            "history_points_count": history_count,
            "open_problems_count": open_problem_count,
            "open_problem_max_rank": max_rank,
            "runtime_status": runtime_status,
            "latest_metric_clock": latest_metric_clock_value,
        }

    def list_host_items(self, host_id: int) -> list[dict]:
        rows = (
            self.db.query(
                ZabbixItem.id,
                ZabbixItem.zabbix_item_id,
                ZabbixItem.key_,
                ZabbixItem.name,
                ZabbixItem.interface_id,
                ZabbixItem.metric_family,
                ZabbixItem.value_type,
                ZabbixItem.update_interval_sec,
                ZabbixItem.enabled_for_monitoring,
                ZabbixItem.enabled_for_prediction,
                ZabbixItem.last_sync_clock,
                ZabbixItem.created_at,
                ZabbixItem.updated_at,
                HostInterface.interface_name.label("interface_name"),
                ItemLatestValue.clock.label("latest_clock"),
                ItemLatestValue.numeric_value.label("latest_numeric_value"),
                ItemLatestValue.raw_value_text.label("latest_raw_value_text"),
                ItemLatestValue.display_value.label("latest_display_value"),
                ItemLatestValue.value_type.label("latest_value_type"),
                Host.role.label("host_role"),
                Host.availability.label("host_availability"),
                Host.snmp_available.label("host_snmp_available"),
                Host.agent_available.label("host_agent_available"),
            )
            .join(Host, Host.id == ZabbixItem.host_id)
            .outerjoin(HostInterface, HostInterface.id == ZabbixItem.interface_id)
            .outerjoin(ItemLatestValue, ItemLatestValue.item_id == ZabbixItem.id)
            .filter(ZabbixItem.host_id == host_id)
            .order_by(ZabbixItem.id.asc())
            .all()
        )

        results = []
        for row in rows:
            latest_clock = int(row.latest_clock) if row.latest_clock is not None else None
            value_type = int(
                row.latest_value_type if row.latest_value_type is not None else row.value_type
            )
            raw_value = row.latest_raw_value_text
            if raw_value is None and row.latest_numeric_value is not None:
                raw_value = str(row.latest_numeric_value)
            display_value = row.latest_display_value or raw_value
            host_down = self._is_host_down(
                role=row.host_role,
                availability=row.host_availability,
                snmp_available=row.host_snmp_available,
                agent_available=row.host_agent_available,
            )
            is_stale = self._is_item_stale(latest_clock, row.update_interval_sec)
            data_state = "host_down" if host_down else ("stale" if is_stale else "fresh")

            effective_numeric_value = (
                float(row.latest_numeric_value)
                if row.latest_numeric_value is not None and data_state == "fresh"
                else None
            )
            effective_raw_value = raw_value if data_state == "fresh" else None
            effective_display_value = display_value if data_state == "fresh" else None

            results.append(
                {
                    "id": row.id,
                    "zabbix_item_id": row.zabbix_item_id,
                    "key": row.key_,
                    "name": row.name,
                    "interface_id": row.interface_id,
                    "interface_name": row.interface_name,
                    "metric_family": row.metric_family,
                    "value_type": value_type,
                    "update_interval_sec": row.update_interval_sec,
                    "enabled_for_monitoring": row.enabled_for_monitoring,
                    "enabled_for_prediction": row.enabled_for_prediction,
                    "last_sync_clock": row.last_sync_clock,
                    "created_at": str(row.created_at) if row.created_at else None,
                    "updated_at": str(row.updated_at) if row.updated_at else None,
                    "latest_metric_clock": latest_clock,
                    "latest_numeric_value": effective_numeric_value,
                    "latest_raw_value": effective_raw_value,
                    "latest_display_value": effective_display_value,
                    "last_known_numeric_value": (
                        float(row.latest_numeric_value) if row.latest_numeric_value is not None else None
                    ),
                    "last_known_raw_value": raw_value,
                    "last_known_display_value": display_value,
                    "is_stale": is_stale,
                    "host_down": host_down,
                    "data_state": data_state,
                }
            )

        return results

    def list_host_interfaces(self, host_id: int) -> list[dict]:
        rows = (
            self.db.query(HostInterface)
            .filter(HostInterface.host_id == host_id)
            .order_by(HostInterface.name.asc(), HostInterface.id.asc())
            .all()
        )

        return [
            {
                "id": row.id,
                "host_id": row.host_id,
                "if_index": row.if_index,
                "name": row.name,
                "display_name": row.display_name,
                "type": row.type,
                "description": row.description,
                "speed_bps": row.speed_bps,
                "admin_status": row.admin_status,
                "oper_status": row.oper_status,
                "enabled_for_monitoring": row.enabled_for_monitoring,
                "enabled_for_prediction": row.enabled_for_prediction,
                "last_seen_at": str(row.last_seen_at) if row.last_seen_at else None,
                "created_at": str(row.created_at) if row.created_at else None,
                "updated_at": str(row.updated_at) if row.updated_at else None,
            }
            for row in rows
        ]

    def list_host_latest_values(self, host_id: int) -> list[dict]:
        rows = (
            self.db.query(
                ZabbixItem.id.label("item_id"),
                ZabbixItem.key_,
                ZabbixItem.name,
                ZabbixItem.metric_family,
                ZabbixItem.value_type,
                ZabbixItem.update_interval_sec,
                HostInterface.interface_name.label("interface_name"),
                ItemLatestValue.clock,
                ItemLatestValue.numeric_value,
                ItemLatestValue.raw_value_text,
                ItemLatestValue.display_value,
                ItemLatestValue.value_type.label("latest_value_type"),
                Host.role.label("host_role"),
                Host.availability.label("host_availability"),
                Host.snmp_available.label("host_snmp_available"),
                Host.agent_available.label("host_agent_available"),
            )
            .join(Host, Host.id == ZabbixItem.host_id)
            .outerjoin(HostInterface, HostInterface.id == ZabbixItem.interface_id)
            .outerjoin(ItemLatestValue, ItemLatestValue.item_id == ZabbixItem.id)
            .filter(ZabbixItem.host_id == host_id)
            .order_by(ZabbixItem.id.asc())
            .all()
        )

        result: list[dict] = []
        for row in rows:
            latest_clock = int(row.clock) if row.clock is not None else None
            value_type = int(
                row.latest_value_type if row.latest_value_type is not None else row.value_type
            )
            raw_value = row.raw_value_text
            if raw_value is None and row.numeric_value is not None:
                raw_value = str(row.numeric_value)
            display_value = row.display_value or raw_value
            host_down = self._is_host_down(
                role=row.host_role,
                availability=row.host_availability,
                snmp_available=row.host_snmp_available,
                agent_available=row.host_agent_available,
            )
            is_stale = self._is_item_stale(latest_clock, row.update_interval_sec)
            data_state = "host_down" if host_down else ("stale" if is_stale else "fresh")

            effective_raw_value = raw_value if data_state == "fresh" else None
            effective_display_value = display_value if data_state == "fresh" else None

            result.append(
                {
                    "item_id": row.item_id,
                    "key": row.key_,
                    "name": row.name,
                    "metric_family": row.metric_family,
                    "interface_name": row.interface_name,
                    "raw_value": effective_raw_value,
                    "display_value": effective_display_value,
                    "value_type": value_type,
                    "clock": latest_clock,
                    "last_known_raw_value": raw_value,
                    "last_known_display_value": display_value,
                    "is_stale": is_stale,
                    "host_down": host_down,
                    "data_state": data_state,
                }
            )

        return result

    def get_host_metric_history(
        self,
        host_id: int,
        limit: int = 200,
        item_id: int | None = None,
        key_contains: str | None = None,
    ) -> list[dict]:
        query = (
            self.db.query(MetricHistory, ZabbixItem)
            .join(ZabbixItem, ZabbixItem.id == MetricHistory.item_id)
            .filter(ZabbixItem.host_id == host_id)
        )

        if item_id is not None:
            query = query.filter(ZabbixItem.id == item_id)

        if key_contains:
            query = query.filter(ZabbixItem.key_.ilike(f"%{key_contains}%"))

        rows = (
            query.order_by(MetricHistory.clock.desc(), MetricHistory.id.desc())
            .limit(limit)
            .all()
        )

        return [
            {
                "history_id": metric.id,
                "item_id": item.id,
                "zabbix_item_id": item.zabbix_item_id,
                "key": item.key_,
                "name": item.name,
                "value_type": int(metric.value_type if metric.value_type is not None else item.value_type),
                "clock": int(metric.clock),
                "value": float(metric.numeric_value) if metric.numeric_value is not None else None,
                "raw_value": metric.raw_value_text,
                "display_value": metric.display_value,
                "collected_at": str(metric.collected_at) if metric.collected_at else None,
            }
            for metric, item in rows
        ]

    def list_problems(
        self,
        host_id: int | None = None,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
        dedup: bool = False,
        dedup_window_seconds: int = 900,
    ) -> tuple[int, list[dict]]:
        query = (
            self.db.query(ZabbixProblem, Host)
            .join(Host, Host.id == ZabbixProblem.host_id)
        )

        if host_id is not None:
            query = query.filter(ZabbixProblem.host_id == host_id)

        if status:
            query = query.filter(ZabbixProblem.status == status)

        results: list[dict] = []
        if not dedup:
            total = query.count()
            rows = (
                query.order_by(ZabbixProblem.problem_clock.desc(), ZabbixProblem.id.desc())
                .offset(offset)
                .limit(limit)
                .all()
            )
            for problem, host in rows:
                results.append(
                    {
                        "id": problem.id,
                        "host_id": host.id,
                        "interface_id": problem.interface_id,
                        "host": host.host,
                        "name": host.host,
                        "ip_address": host.ip_address,
                        "zabbix_event_id": problem.zabbix_event_id,
                        "zabbix_trigger_id": problem.zabbix_trigger_id,
                        "problem_name": problem.name,
                        "severity": problem.severity,
                        "status": problem.status,
                        "acknowledged": problem.acknowledged,
                        "problem_clock": str(problem.problem_clock) if problem.problem_clock else None,
                        "resolved_clock": str(problem.resolved_clock) if problem.resolved_clock else None,
                        "collected_at": str(problem.collected_at) if problem.collected_at else None,
                    }
                )
            return total, results

        rows = (
            query.order_by(ZabbixProblem.problem_clock.desc(), ZabbixProblem.id.desc())
            .all()
        )

        grouped: dict[str, dict] = {}
        window = max(60, int(dedup_window_seconds or 900))
        for problem, host in rows:
            problem_clock_epoch = (
                int(problem.problem_clock.timestamp())
                if problem.problem_clock is not None
                else 0
            )
            time_bucket = problem_clock_epoch // window if problem_clock_epoch else 0
            semantic_rank = self._problem_semantic_rank(problem.name, problem.severity)
            normalized_name = self._normalize_problem_signature(problem.name)
            signature = (
                f"{host.id}|{str(problem.status or '').upper()}|"
                f"{semantic_rank}|{normalized_name}|{time_bucket}"
            )
            stable_id = self._stable_signature_id(f"problem:{signature}")
            existing = grouped.get(signature)
            if existing is None:
                grouped[signature] = {
                    "id": stable_id,
                    "host_id": host.id,
                    "interface_id": problem.interface_id,
                    "host": host.host,
                    "name": host.host,
                    "ip_address": host.ip_address,
                    "zabbix_event_id": problem.zabbix_event_id,
                    "zabbix_trigger_id": problem.zabbix_trigger_id,
                    "problem_name": problem.name,
                    "severity": problem.severity,
                    "status": problem.status,
                    "acknowledged": problem.acknowledged,
                    "problem_clock_dt": problem.problem_clock,
                    "problem_clock": str(problem.problem_clock) if problem.problem_clock else None,
                    "resolved_clock": str(problem.resolved_clock) if problem.resolved_clock else None,
                    "collected_at": str(problem.collected_at) if problem.collected_at else None,
                    "occurrence_count": 1,
                    "source_problem_ids": [int(problem.id)],
                    "dedup_signature": signature,
                }
                continue

            existing["occurrence_count"] += 1
            existing["source_problem_ids"].append(int(problem.id))

            current_clock = existing.get("problem_clock_dt")
            if current_clock is None or (
                problem.problem_clock is not None and problem.problem_clock >= current_clock
            ):
                existing["interface_id"] = problem.interface_id
                existing["zabbix_event_id"] = problem.zabbix_event_id
                existing["zabbix_trigger_id"] = problem.zabbix_trigger_id
                existing["problem_name"] = problem.name
                existing["severity"] = problem.severity
                existing["status"] = problem.status
                existing["acknowledged"] = problem.acknowledged
                existing["problem_clock_dt"] = problem.problem_clock
                existing["problem_clock"] = str(problem.problem_clock) if problem.problem_clock else None
                existing["resolved_clock"] = str(problem.resolved_clock) if problem.resolved_clock else None
                existing["collected_at"] = str(problem.collected_at) if problem.collected_at else None

        deduped_rows = list(grouped.values())
        deduped_rows.sort(
            key=lambda row: (
                row.get("problem_clock_dt") is not None,
                row.get("problem_clock_dt"),
                int(row.get("occurrence_count") or 0),
            ),
            reverse=True,
        )

        paged = deduped_rows[offset: offset + limit]
        for row in paged:
            row.pop("problem_clock_dt", None)
        return len(deduped_rows), paged

    def list_topology_links(
        self,
        active_only: bool = True,
        limit: int = 500,
        offset: int = 0,
    ) -> tuple[int, list[dict]]:
        src_host = aliased(Host)
        dst_host = aliased(Host)
        src_interface = aliased(HostInterface)
        dst_interface = aliased(HostInterface)

        query = (
            self.db.query(
                TopologyLink,
                src_host,
                dst_host,
                src_interface,
                dst_interface,
            )
            .join(src_host, src_host.id == TopologyLink.src_host_id)
            .join(dst_host, dst_host.id == TopologyLink.dst_host_id)
            .join(src_interface, src_interface.id == TopologyLink.src_interface_id)
            .join(dst_interface, dst_interface.id == TopologyLink.dst_interface_id)
        )

        if active_only:
            query = query.filter(TopologyLink.is_active.is_(True))

        total = query.count()
        rows = (
            query.order_by(TopologyLink.id.asc())
            .offset(offset)
            .limit(limit)
            .all()
        )

        results: list[dict] = []
        for link, src_h, dst_h, src_if, dst_if in rows:
            results.append(
                {
                    "id": link.id,
                    "src_host_id": link.src_host_id,
                    "src_host": src_h.host,
                    "src_host_name": src_h.host,
                    "src_interface_id": link.src_interface_id,
                    "src_interface": src_if.name,
                    "dst_host_id": link.dst_host_id,
                    "dst_host": dst_h.host,
                    "dst_host_name": dst_h.host,
                    "dst_interface_id": link.dst_interface_id,
                    "dst_interface": dst_if.name,
                    "link_type": link.link_type,
                    "discovery_source": link.discovery_source,
                    "is_active": link.is_active,
                    "first_seen_at": str(link.first_seen_at) if link.first_seen_at else None,
                    "last_seen_at": str(link.last_seen_at) if link.last_seen_at else None,
                }
            )

        return total, results

    def dashboard_summary(self) -> dict:
        total_hosts = self._non_external_hosts_query().with_entities(func.count(Host.id)).scalar() or 0
        total_items = self.db.query(func.count(ZabbixItem.id)).scalar() or 0
        total_history_points = self.db.query(func.count(MetricHistory.id)).scalar() or 0
        total_problems = self.db.query(func.count(ZabbixProblem.id)).scalar() or 0
        total_topology_links = self.db.query(func.count(TopologyLink.id)).scalar() or 0

        open_problems = (
            self.db.query(func.count(ZabbixProblem.id))
            .filter(ZabbixProblem.status == "PROBLEM")
            .scalar()
            or 0
        )
        resolved_problems = (
            self.db.query(func.count(ZabbixProblem.id))
            .filter(ZabbixProblem.status == "RESOLVED")
            .scalar()
            or 0
        )

        latest_metric_clock = self.db.query(func.max(MetricHistory.clock)).scalar()
        latest_problem_collection = self.db.query(func.max(ZabbixProblem.collected_at)).scalar()

        return {
            "totals": {
                "hosts": total_hosts,
                "zabbix_items": total_items,
                "metric_history_points": total_history_points,
                "zabbix_problems": total_problems,
                "topology_links": total_topology_links,
            },
            "problems": {
                "open": open_problems,
                "resolved": resolved_problems,
            },
            "latest_metric_clock": int(latest_metric_clock) if latest_metric_clock is not None else None,
            "latest_problem_collection": (
                str(latest_problem_collection) if latest_problem_collection else None
            ),
        }
