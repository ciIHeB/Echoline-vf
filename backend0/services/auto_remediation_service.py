from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
from threading import Lock
import re
import time
from typing import Any

from config import settings
from services.admin_alert_service import AdminAlertService
from services.ai_test_model_service import AITestModelService
from services.ansible_service import AnsibleService
from services.auto_policy_service import MODE_AUTO_ALWAYS, MODE_IGNORED, AutoPolicyService
from services.raw_query_service import RawQueryService

_AUTO_REMEDIATION_LOCK = Lock()
_AUTO_REMEDIATION_HISTORY: deque[dict[str, Any]] = deque(maxlen=300)
_LAST_ACTION_BY_SIGNATURE: dict[str, float] = {}
_PERSISTENT_PROBLEMS: dict[str, dict[str, Any]] = {}

_INTERFACE_ALIAS_REWRITES: tuple[tuple[str, str], ...] = (
    ("gigabitethernet", "gi"),
    ("fastethernet", "fa"),
    ("tengigabitethernet", "te"),
    ("ethernet", "et"),
    ("port-channel", "po"),
    ("portchannel", "po"),
    ("loopback", "lo"),
)

_INTERFACE_ANSIBLE_CANONICAL_PREFIXES: tuple[tuple[str, str], ...] = (
    ("tengigabitethernet", "TenGigabitEthernet"),
    ("gigabitethernet", "GigabitEthernet"),
    ("fastethernet", "FastEthernet"),
    ("ethernet", "Ethernet"),
    ("port-channel", "Port-channel"),
    ("portchannel", "Port-channel"),
    ("loopback", "Loopback"),
    ("te", "TenGigabitEthernet"),
    ("gi", "GigabitEthernet"),
    ("fa", "FastEthernet"),
    ("et", "Ethernet"),
    ("po", "Port-channel"),
    ("lo", "Loopback"),
)

_INTERFACE_STATUS_MAP: dict[int, str] = {
    1: "up",
    2: "down",
    3: "testing",
}

_INTERFACE_PHYSICAL_PREFIXES: tuple[str, ...] = (
    "et",
    "eth",
    "fa",
    "fastethernet",
    "gi",
    "gigabitethernet",
    "te",
    "tengigabitethernet",
    "ge",
    "xe",
    "se",
    "serial",
)

_INTERFACE_NON_PHYSICAL_PREFIXES: tuple[str, ...] = (
    "bv",
    "vlan",
    "vl",
    "vo",
    "loopback",
    "lo",
    "port-channel",
    "po",
    "tu",
    "tunnel",
)

_RESTART_UPTIME_RE = re.compile(r"has been restarted\s*\(uptime\s*<\s*10m\)", flags=re.IGNORECASE)

_CATEGORY_POLICY: dict[str, dict[str, str]] = {
    "INTERFACE_LINK_DOWN": {
        "mode": "auto",
        "reason": "Safe auto only on physical interfaces with admin up / oper down.",
        "playbook": "repair-interface-pro.yml",
    },
    "HOST_AGENT_UNAVAILABLE": {
        "mode": "semi_auto",
        "reason": "Auto restart agent only when host reachability is confirmed.",
        "playbook": "restart-zabbix-agent.yml",
    },
    "HOST_TIME_DESYNC": {
        "mode": "semi_auto",
        "reason": "Auto NTP sync is usually safe after validation.",
        "playbook": "sync-time.yml",
    },
    "HOST_LOAD_HIGH": {
        "mode": "manual",
        "reason": "Needs root-cause analysis before remediation.",
        "playbook": "diagnose-load.yml",
    },
    "HOST_CPU_HIGH": {
        "mode": "manual",
        "reason": "Needs workload/process analysis before remediation.",
        "playbook": "diagnose-cpu.yml",
    },
    "HOST_DISK_LOW": {
        "mode": "manual",
        "reason": "Cleanup/deletion can be risky without review.",
        "playbook": "diagnose-disk.yml",
    },
    "INTERFACE_HALF_DUPLEX": {
        "mode": "manual",
        "reason": "Speed/duplex changes can impact production links.",
        "playbook": "review-duplex.yml",
    },
    "HOST_UNREACHABLE_ICMP": {
        "mode": "manual",
        "reason": "Can indicate WAN/path outage; avoid blind automation.",
        "playbook": "diagnose-reachability.yml",
    },
    "INTERFACE_SPEED_LOWER": {
        "mode": "manual",
        "reason": "Requires peer validation and negotiated speed review.",
        "playbook": "review-speed-negotiation.yml",
    },
    "HOST_RECENT_RESTART": {
        "mode": "manual",
        "reason": "Informational/anomaly event; usually no direct repair action.",
        "playbook": "none",
    },
    "HOST_PACKAGES_CHANGED": {
        "mode": "manual",
        "reason": "Change-control event; do not auto rollback.",
        "playbook": "none",
    },
    "ZABBIX_ITEMS_MISSING_DATA": {
        "mode": "manual",
        "reason": "Monitoring-side issue; investigate collector/server.",
        "playbook": "diagnose-monitoring-pipeline.yml",
    },
    "OTHER": {
        "mode": "manual",
        "reason": "Unknown pattern; keep human validation.",
        "playbook": "none",
    },
}

_HOST_NAME_ALIASES: dict[str, str] = {
    "iou1-core": "sw-core",
    "sw-core": "sw-core",
    "iou4-usine": "sw-usine",
    "sw-usine": "sw-usine",
    "iou5-storage": "sw-storage",
    "sw-storage": "sw-storage",
    "r1": "rtr1",
    "rtr1": "rtr1",
}


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_int(value: Any) -> int | None:
    try:
        if value is None:
            return None
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _normalize_interface_token(name: str | None) -> str:
    text = str(name or "").strip().lower().replace(" ", "")
    if not text:
        return ""
    for source, target in _INTERFACE_ALIAS_REWRITES:
        text = text.replace(source, target)
    return text


def _expand_interface_name_for_ansible(name: str | None) -> str:
    compact = str(name or "").strip().replace(" ", "")
    if not compact:
        return ""
    lowered = compact.lower()
    for prefix, replacement in _INTERFACE_ANSIBLE_CANONICAL_PREFIXES:
        if lowered.startswith(prefix):
            suffix = compact[len(prefix):]
            if not suffix:
                return replacement
            if suffix[0].isalnum() or suffix[0] in {"/", ".", ":"}:
                return f"{replacement}{suffix}"
    return compact


def _normalize_interface_state(value: Any) -> str:
    numeric = _to_int(value)
    if numeric is None:
        return "unknown"
    return _INTERFACE_STATUS_MAP.get(numeric, "unknown")


def _action_signature(host_name: str, fault_id: str, interface_name: str | None) -> str:
    return f"{host_name.strip().lower()}|{fault_id.strip().upper()}|{_normalize_interface_token(interface_name)}"


def _alias_host_name(value: str | None) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return _HOST_NAME_ALIASES.get(text.lower(), text)


def _is_physical_interface_name(interface_name: str | None) -> bool:
    token = _normalize_interface_token(interface_name)
    if not token:
        return False
    for prefix in _INTERFACE_NON_PHYSICAL_PREFIXES:
        if token.startswith(prefix):
            return False
    for prefix in _INTERFACE_PHYSICAL_PREFIXES:
        if token.startswith(prefix):
            return True
    return False


def _problem_category(problem_name: str | None) -> str:
    text = str(problem_name or "").strip().lower()
    if not text:
        return "OTHER"

    if "zabbix agent is not available" in text:
        return "HOST_AGENT_UNAVAILABLE"
    if "system time is out of sync" in text:
        return "HOST_TIME_DESYNC"
    if _RESTART_UPTIME_RE.search(text):
        return "HOST_RECENT_RESTART"
    if ("interface " in text and "link down" in text) or "interface down" in text:
        return "INTERFACE_LINK_DOWN"
    if "half-duplex" in text:
        return "INTERFACE_HALF_DUPLEX"
    if "unavailable by icmp" in text or "host is down" in text:
        return "HOST_UNREACHABLE_ICMP"
    if "load average is too high" in text:
        return "HOST_LOAD_HIGH"
    if "high cpu utilization" in text:
        return "HOST_CPU_HIGH"
    if "space is low" in text:
        return "HOST_DISK_LOW"
    if "number of installed packages has been changed" in text:
        return "HOST_PACKAGES_CHANGED"
    if "missing data for over 10 minutes" in text:
        return "ZABBIX_ITEMS_MISSING_DATA"
    if "changed to lower speed than it was before" in text:
        return "INTERFACE_SPEED_LOWER"
    return "OTHER"


class AutoRemediationService:
    def __init__(
        self,
        *,
        ai_service: AITestModelService | None = None,
        ansible_service: AnsibleService | None = None,
        policy_service: AutoPolicyService | None = None,
        admin_alert_service: AdminAlertService | None = None,
    ) -> None:
        self.ai_service = ai_service or AITestModelService()
        self.ansible_service = ansible_service or AnsibleService()
        self.policy_service = policy_service or AutoPolicyService()
        self.admin_alert_service = admin_alert_service or AdminAlertService()

    def settings_snapshot(self) -> dict[str, Any]:
        return {
            "enabled": bool(settings.auto_remediation_enabled),
            "run_after_ingestion": bool(settings.auto_remediation_run_after_ingestion),
            "ingestion_interval_seconds": int(settings.ingestion_interval_seconds),
            "include_risk_before_problem": bool(settings.auto_remediation_include_risk),
            "min_confidence": float(settings.auto_remediation_min_confidence),
            "cooldown_seconds": int(settings.auto_remediation_cooldown_seconds),
            "max_actions_per_run": int(settings.auto_remediation_max_actions_per_run),
            "allowed_fault_ids": list(settings.auto_remediation_allowed_fault_ids),
            "notify_admin_on_persistent": bool(settings.auto_remediation_notify_admin_on_persistent),
            "escalate_after_seconds": int(settings.auto_remediation_escalate_after_seconds),
            "escalate_after_attempts": int(settings.auto_remediation_escalate_after_attempts),
        }

    def policy_rules(self) -> dict[str, Any]:
        rows = self.policy_service.list_rules()
        auto_always = [row for row in rows if str(row.get("mode")) == MODE_AUTO_ALWAYS]
        ignored = [row for row in rows if str(row.get("mode")) == MODE_IGNORED]
        return {
            "count": len(rows),
            "auto_always_count": len(auto_always),
            "ignored_count": len(ignored),
            "rules": rows,
            "auto_always_rules": auto_always,
            "ignored_rules": ignored,
        }

    def upsert_policy_rule(
        self,
        *,
        host: str,
        category: str,
        mode: str,
        updated_by: str = "api",
    ) -> dict[str, Any]:
        row = self.policy_service.set_mode(
            host=host,
            category=category,
            mode=mode,
            updated_by=updated_by,
        )
        return {
            "rule": row,
            "summary": self.policy_rules(),
        }

    def remove_policy_rule(self, *, host: str, category: str) -> dict[str, Any]:
        removed = self.policy_service.remove_mode(host=host, category=category)
        return {
            "removed": bool(removed),
            "summary": self.policy_rules(),
        }

    def problem_catalog(self, *, lookback_days: int = 30) -> dict[str, Any]:
        safe_days = max(1, min(365, int(lookback_days)))
        start_dt = datetime.now(timezone.utc) - timedelta(days=safe_days)

        query = RawQueryService()
        try:
            _, rows = query.list_problems(
                status=None,
                limit=5000,
                offset=0,
                dedup=False,
            )
        finally:
            query.close()

        filtered_rows: list[dict[str, Any]] = []
        for row in rows:
            clock_text = str(row.get("problem_clock") or "").strip()
            if not clock_text:
                continue
            try:
                problem_dt = datetime.fromisoformat(clock_text.replace("Z", "+00:00"))
            except ValueError:
                continue

            if problem_dt.tzinfo is None:
                problem_dt = problem_dt.replace(tzinfo=timezone.utc)
            if problem_dt < start_dt:
                continue

            filtered_rows.append(row)

        buckets: dict[str, dict[str, Any]] = {}
        for row in filtered_rows:
            name = str(row.get("problem_name") or "").strip()
            category = _problem_category(name)
            status = str(row.get("status") or "").strip().upper()
            host_name = str(row.get("host") or "").strip()

            bucket = buckets.get(category)
            if bucket is None:
                policy = _CATEGORY_POLICY.get(category, _CATEGORY_POLICY["OTHER"])
                bucket = {
                    "category": category,
                    "policy_mode": policy["mode"],
                    "policy_reason": policy["reason"],
                    "playbook": policy["playbook"],
                    "total_count": 0,
                    "open_count": 0,
                    "resolved_count": 0,
                    "hosts": set(),
                    "sample_problem_name": name,
                }
                buckets[category] = bucket

            bucket["total_count"] = int(bucket["total_count"]) + 1
            if status == "PROBLEM":
                bucket["open_count"] = int(bucket["open_count"]) + 1
            elif status == "RESOLVED":
                bucket["resolved_count"] = int(bucket["resolved_count"]) + 1
            if host_name:
                bucket["hosts"].add(host_name)

        categories: list[dict[str, Any]] = []
        totals = {"events": 0, "open": 0, "resolved": 0}
        for row in buckets.values():
            hosts_sorted = sorted(str(value) for value in row["hosts"])
            payload = {
                "category": row["category"],
                "policy_mode": row["policy_mode"],
                "policy_reason": row["policy_reason"],
                "playbook": row["playbook"],
                "total_count": int(row["total_count"]),
                "open_count": int(row["open_count"]),
                "resolved_count": int(row["resolved_count"]),
                "hosts_count": len(hosts_sorted),
                "hosts": hosts_sorted,
                "sample_problem_name": row["sample_problem_name"],
            }
            categories.append(payload)
            totals["events"] += payload["total_count"]
            totals["open"] += payload["open_count"]
            totals["resolved"] += payload["resolved_count"]

        categories.sort(
            key=lambda item: (
                int(item.get("open_count") or 0),
                int(item.get("total_count") or 0),
            ),
            reverse=True,
        )

        return {
            "generated_at": _utcnow_iso(),
            "lookback_days": safe_days,
            "window_start": start_dt.isoformat(),
            "totals": totals,
            "categories": categories,
        }

    def history(self, *, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(500, int(limit)))
        with _AUTO_REMEDIATION_LOCK:
            rows = list(_AUTO_REMEDIATION_HISTORY)
        return rows[-safe_limit:][::-1]

    def _record_history(self, payload: dict[str, Any]) -> None:
        row = dict(payload)
        row.setdefault("created_at", _utcnow_iso())
        with _AUTO_REMEDIATION_LOCK:
            _AUTO_REMEDIATION_HISTORY.append(row)

    def _cooldown_remaining_seconds(self, signature: str) -> int:
        cooldown = int(settings.auto_remediation_cooldown_seconds)
        now = time.monotonic()
        with _AUTO_REMEDIATION_LOCK:
            last = _LAST_ACTION_BY_SIGNATURE.get(signature)
        if last is None:
            return 0
        remaining = int(round(cooldown - (now - last)))
        return max(0, remaining)

    def _mark_action_timestamp(self, signature: str) -> None:
        with _AUTO_REMEDIATION_LOCK:
            _LAST_ACTION_BY_SIGNATURE[signature] = time.monotonic()

    def _touch_persistent_problem(
        self,
        *,
        signature: str,
        host: str,
        category: str,
        fault_id: str,
        interface_name: str | None,
        policy_mode: str | None,
        reason: str | None,
    ) -> dict[str, Any]:
        now_mono = time.monotonic()
        now_iso = _utcnow_iso()

        with _AUTO_REMEDIATION_LOCK:
            row = _PERSISTENT_PROBLEMS.get(signature)
            if row is None:
                row = {
                    "signature": signature,
                    "host": host,
                    "category": category,
                    "fault_id": fault_id,
                    "interface_name": interface_name,
                    "policy_mode": policy_mode,
                    "first_seen_at": now_iso,
                    "first_seen_monotonic": now_mono,
                    "last_seen_at": now_iso,
                    "last_seen_monotonic": now_mono,
                    "seen_cycles": 1,
                    "attempt_count": 0,
                    "success_count": 0,
                    "failure_count": 0,
                    "last_attempt_at": None,
                    "last_attempt_success": None,
                    "last_escalated_at": None,
                    "last_escalated_monotonic": None,
                    "escalation_count": 0,
                    "last_reason": reason,
                }
                _PERSISTENT_PROBLEMS[signature] = row
                return dict(row)

            row["host"] = host
            row["category"] = category
            row["fault_id"] = fault_id
            row["interface_name"] = interface_name
            row["policy_mode"] = policy_mode
            row["last_seen_at"] = now_iso
            row["last_seen_monotonic"] = now_mono
            row["seen_cycles"] = int(row.get("seen_cycles") or 0) + 1
            if reason:
                row["last_reason"] = reason
            return dict(row)

    def _mark_persistent_attempt(self, *, signature: str, success: bool) -> None:
        now_iso = _utcnow_iso()
        with _AUTO_REMEDIATION_LOCK:
            row = _PERSISTENT_PROBLEMS.get(signature)
            if row is None:
                return
            row["attempt_count"] = int(row.get("attempt_count") or 0) + 1
            if success:
                row["success_count"] = int(row.get("success_count") or 0) + 1
            else:
                row["failure_count"] = int(row.get("failure_count") or 0) + 1
            row["last_attempt_at"] = now_iso
            row["last_attempt_success"] = bool(success)

    def _drop_resolved_persistent(self, *, active_signatures: set[str]) -> None:
        with _AUTO_REMEDIATION_LOCK:
            dead = [sig for sig in _PERSISTENT_PROBLEMS.keys() if sig not in active_signatures]
            for sig in dead:
                _PERSISTENT_PROBLEMS.pop(sig, None)

    def _find_interface_snapshot(
        self,
        *,
        query: RawQueryService,
        host_id: int,
        interface_name: str | None,
    ) -> dict[str, Any] | None:
        target = str(interface_name or "").strip()
        if not target:
            return None

        normalized_target = _normalize_interface_token(target)
        interfaces = query.list_host_interfaces(host_id=host_id)

        for row in interfaces:
            candidate = str(row.get("name") or row.get("display_name") or "").strip()
            if not candidate:
                continue
            if candidate.lower() == target.lower():
                return row
            if _normalize_interface_token(candidate) == normalized_target:
                return row

        return None

    def _build_host_prediction(
        self,
        *,
        query: RawQueryService,
        host_id: int,
    ) -> dict[str, Any]:
        host = query.get_host_by_id(host_id)
        if host is None:
            raise ValueError("Host not found")

        latest_values = query.list_host_latest_values(host_id=host_id)
        history_rows = query.get_host_metric_history(host_id=host_id, limit=1000)

        open_total, open_problems = query.list_problems(
            host_id=host_id,
            status="PROBLEM",
            limit=20,
            offset=0,
            dedup=True,
            dedup_window_seconds=900,
        )

        open_problem_names: list[str] = []
        for row in open_problems:
            problem_name = str(row.get("problem_name") or "").strip()
            if problem_name and problem_name not in open_problem_names:
                open_problem_names.append(problem_name)

        raw_problem = open_problem_names[0] if open_problem_names else None
        nearest_problem = self.ai_service.prepare_nearest_problem(raw_problem)

        feature_row = self.ai_service.build_feature_row_from_host(
            host=host,
            latest_values=latest_values,
            history_rows=history_rows,
        )
        prediction = self.ai_service.predict(
            data=feature_row,
            nearest_problem=nearest_problem,
        )
        final_decision = self.ai_service.build_final_decision(
            prediction_result=prediction,
            feature_row=feature_row,
            nearest_problem=nearest_problem,
            raw_problem=raw_problem,
            open_problem_names=open_problem_names,
        )
        return {
            "host": host,
            "open_problems_count": int(open_total),
            "open_problems": open_problem_names,
            "feature_row": feature_row,
            "prediction_result": prediction,
            "final_decision": final_decision,
        }

    def plan(
        self,
        *,
        include_risk_before_problem: bool | None = None,
        min_confidence: float | None = None,
    ) -> dict[str, Any]:
        include_risk = (
            bool(settings.auto_remediation_include_risk)
            if include_risk_before_problem is None
            else bool(include_risk_before_problem)
        )
        threshold = (
            float(settings.auto_remediation_min_confidence)
            if min_confidence is None
            else max(0.0, min(1.0, float(min_confidence)))
        )
        allowed_faults = {value.strip().upper() for value in settings.auto_remediation_allowed_fault_ids if value.strip()}

        query = RawQueryService()
        try:
            hosts = query.list_hosts()
            candidates: list[dict[str, Any]] = []
            errors: list[dict[str, Any]] = []

            for host_row in hosts:
                host_id = _to_int(host_row.get("id"))
                if host_id is None:
                    continue

                try:
                    prediction_payload = self._build_host_prediction(query=query, host_id=host_id)
                except Exception as exc:
                    errors.append(
                        {
                            "host_id": host_row.get("id"),
                            "host": host_row.get("host"),
                            "error": str(exc),
                        }
                    )
                    continue

                final_decision = prediction_payload.get("final_decision")
                if not isinstance(final_decision, dict):
                    continue

                status = str(final_decision.get("status") or "").strip().lower()
                if status not in {"problem", "risk_before_problem"}:
                    continue
                if status == "risk_before_problem" and not include_risk:
                    continue

                confidence = float(final_decision.get("confidence") or 0.0)
                fault = final_decision.get("fault")
                if not isinstance(fault, dict):
                    fault = {}
                fault_id = str(fault.get("fault_id") or "").strip().upper()
                raw_interface_name = str(fault.get("interface_name") or "").strip() or None
                interface_name = _expand_interface_name_for_ansible(raw_interface_name) or None
                suspected_peer_host = str(fault.get("suspected_peer_host") or "").strip() or None
                technical_host_name = str((prediction_payload.get("host") or {}).get("host") or "").strip()
                if not technical_host_name:
                    technical_host_name = str(host_row.get("host") or "").strip()
                inventory_host_name = _alias_host_name(technical_host_name) or technical_host_name
                primary_problem_name = ""
                open_problems = prediction_payload.get("open_problems") or []
                if isinstance(open_problems, list) and open_problems:
                    primary_problem_name = str(open_problems[0] or "").strip()
                if not primary_problem_name:
                    primary_problem_name = str(fault.get("fault_name") or "").strip()
                category = _problem_category(primary_problem_name)
                category_policy = _CATEGORY_POLICY.get(category, _CATEGORY_POLICY["OTHER"])
                category_default_mode = str(category_policy.get("mode") or "manual")
                host_policy_mode = self.policy_service.get_mode(
                    host=inventory_host_name,
                    category=category,
                )
                effective_policy_mode = host_policy_mode or category_default_mode

                signature = _action_signature(
                    host_name=inventory_host_name,
                    fault_id=fault_id,
                    interface_name=interface_name,
                )
                cooldown_remaining_seconds = self._cooldown_remaining_seconds(signature)
                cooldown_active = cooldown_remaining_seconds > 0
                has_multiple_open_problems = int(prediction_payload.get("open_problems_count") or 0) > 3

                interface_snapshot = self._find_interface_snapshot(
                    query=query,
                    host_id=host_id,
                    interface_name=raw_interface_name or interface_name,
                ) if interface_name else None
                admin_state = _normalize_interface_state(interface_snapshot.get("admin_status")) if interface_snapshot else "unknown"
                oper_state = _normalize_interface_state(interface_snapshot.get("oper_status")) if interface_snapshot else "unknown"
                possible_admin_action = admin_state == "down" and oper_state == "down"
                is_physical_interface = _is_physical_interface_name(raw_interface_name or interface_name)

                confidence_ok = confidence >= threshold
                allowed_fault = fault_id in allowed_faults if fault_id else False

                eligible = False
                action = "manual_review"
                reason = "No automatic rule for this case"
                policy_forces_ignore = effective_policy_mode == MODE_IGNORED
                policy_forces_auto = effective_policy_mode == MODE_AUTO_ALWAYS
                requires_manual_policy_review = effective_policy_mode in {"manual", "semi_auto"}

                if policy_forces_ignore:
                    reason = "Ignored by host/category policy"
                elif requires_manual_policy_review and not policy_forces_auto:
                    reason = f"Category policy mode is '{effective_policy_mode}' (manual validation required)"
                elif not confidence_ok:
                    reason = "Low confidence; manual validation required"
                elif not allowed_fault and not policy_forces_auto:
                    reason = "Fault is outside allowed auto-remediation rules"
                elif fault_id == "F02_LINK_DOWN" and interface_name and not is_physical_interface:
                    reason = "Interface is logical/virtual; skip blind no-shutdown automation"
                elif has_multiple_open_problems:
                    reason = "Multiple active problems on the same host; avoid blind automation"
                elif cooldown_active:
                    reason = "Cooldown is active for this host/fault signature"
                elif fault_id == "F02_LINK_DOWN":
                    if not interface_name:
                        reason = "Interface name is missing from fault context"
                    elif possible_admin_action:
                        reason = "Interface admin+oper are down; likely admin shutdown, not cable failure"
                    elif oper_state == "up":
                        reason = "Interface oper status is up; issue may already be resolved"
                    else:
                        action = "repair_interface"
                        reason = "Link-down auto-remediation rule matched"
                        eligible = True
                elif fault_id == "F07_HALF_DUPLEX_WARN":
                    reason = "Half-duplex warning should be reviewed before applying config changes"
                elif policy_forces_auto:
                    reason = (
                        "Auto always policy exists, but no safe built-in remediation action "
                        "is available for this fault/category yet"
                    )

                candidate = {
                    "host_id": host_id,
                    "host": inventory_host_name,
                    "technical_host": technical_host_name,
                    "inventory_host": inventory_host_name,
                    "role": (prediction_payload.get("host") or {}).get("role"),
                    "location": (prediction_payload.get("host") or {}).get("location"),
                    "problem_category": category,
                    "category_policy": {
                        "mode": category_default_mode,
                        "reason": str(category_policy.get("reason") or ""),
                        "playbook": str(category_policy.get("playbook") or "none"),
                    },
                    "host_policy": {
                        "mode": host_policy_mode,
                        "effective_mode": effective_policy_mode,
                    },
                    "status": status,
                    "confidence": confidence,
                    "final_decision_source": final_decision.get("source"),
                    "final_decision_reason": final_decision.get("reason"),
                    "fault": fault,
                    "open_problems_count": int(prediction_payload.get("open_problems_count") or 0),
                    "open_problems": prediction_payload.get("open_problems") or [],
                    "remediation": {
                        "eligible": eligible,
                        "action": action,
                        "reason": reason,
                        "target_host": inventory_host_name,
                        "target_host_display": inventory_host_name,
                        "interface_name": interface_name,
                        "interface_name_raw": raw_interface_name,
                        "suspected_peer_host": suspected_peer_host,
                        "signature": signature,
                        "cooldown_remaining_seconds": cooldown_remaining_seconds,
                        "safety": {
                            "confidence_ok": confidence_ok,
                            "allowed_fault": allowed_fault,
                            "has_multiple_open_problems": has_multiple_open_problems,
                            "possible_admin_action": possible_admin_action,
                            "interface_is_physical": is_physical_interface,
                            "interface_match": bool(interface_snapshot),
                            "interface_admin_status": admin_state,
                            "interface_oper_status": oper_state,
                            "needs_peer_check": bool(suspected_peer_host),
                        },
                    },
                }
                candidates.append(candidate)

            actionable_count = sum(
                1
                for item in candidates
                if bool((item.get("remediation") or {}).get("eligible"))
            )
            return {
                "generated_at": _utcnow_iso(),
                "settings": {
                    **self.settings_snapshot(),
                    "include_risk_before_problem": include_risk,
                    "min_confidence": threshold,
                },
                "policy_summary": self.policy_rules(),
                "count": len(candidates),
                "actionable_count": actionable_count,
                "candidates": candidates,
                "errors": errors,
            }
        finally:
            query.close()

    def run(
        self,
        *,
        execute: bool,
        include_risk_before_problem: bool | None = None,
        min_confidence: float | None = None,
        max_actions: int | None = None,
    ) -> dict[str, Any]:
        plan = self.plan(
            include_risk_before_problem=include_risk_before_problem,
            min_confidence=min_confidence,
        )
        candidates = list(plan.get("candidates") or [])
        actionable = [
            row for row in candidates
            if bool((row.get("remediation") or {}).get("eligible"))
            and str((row.get("remediation") or {}).get("action") or "") == "repair_interface"
        ]

        # Track currently active problem signatures for persistent escalation logic.
        active_signatures: set[str] = set()
        candidate_by_signature: dict[str, dict[str, Any]] = {}
        for row in candidates:
            remediation = dict(row.get("remediation") or {})
            signature = str(remediation.get("signature") or "").strip()
            if not signature:
                continue

            active_signatures.add(signature)
            candidate_by_signature[signature] = row
            self._touch_persistent_problem(
                signature=signature,
                host=str(row.get("host") or remediation.get("target_host") or "").strip(),
                category=str(row.get("problem_category") or "OTHER").strip().upper() or "OTHER",
                fault_id=str((row.get("fault") or {}).get("fault_id") or "").strip().upper(),
                interface_name=str(remediation.get("interface_name") or "").strip() or None,
                policy_mode=str((row.get("host_policy") or {}).get("effective_mode") or "").strip() or None,
                reason=str(remediation.get("reason") or "").strip() or None,
            )

        # Drop signatures that are no longer present (resolved).
        self._drop_resolved_persistent(active_signatures=active_signatures)

        max_run_actions = int(max_actions or settings.auto_remediation_max_actions_per_run)
        max_run_actions = max(1, min(50, max_run_actions))
        selected = actionable[:max_run_actions]

        executed_actions: list[dict[str, Any]] = []
        skipped_reason = None

        if execute and not settings.auto_remediation_enabled:
            skipped_reason = "AUTO_REMEDIATION_ENABLED=false"
            execute = False

        for row in selected:
            remediation = dict(row.get("remediation") or {})
            signature = str(remediation.get("signature") or "")
            target_host = str(remediation.get("target_host") or "").strip()
            interface_name = str(remediation.get("interface_name") or "").strip()

            execution_result: dict[str, Any] = {
                "host": row.get("host"),
                "host_id": row.get("host_id"),
                "action": remediation.get("action"),
                "target_host": target_host,
                "interface_name": interface_name,
                "executed": bool(execute),
                "success": False,
                "error": None,
                "ansible_result": None,
            }

            if not execute:
                execution_result["success"] = True
                execution_result["mode"] = "dry_run"
                executed_actions.append(execution_result)
                continue

            try:
                ansible_result = self.ansible_service.repair_interface(
                    target_host=target_host,
                    interface_name=interface_name,
                )
                execution_result["ansible_result"] = ansible_result
                execution_result["success"] = True
                self._mark_action_timestamp(signature)
                self._mark_persistent_attempt(signature=signature, success=True)
            except Exception as exc:
                execution_result["error"] = str(exc)
                self._mark_action_timestamp(signature)
                self._mark_persistent_attempt(signature=signature, success=False)

            self._record_history(execution_result)
            executed_actions.append(execution_result)

        if not execute:
            for row in selected:
                remediation = dict(row.get("remediation") or {})
                self._record_history(
                    {
                        "host": row.get("host"),
                        "host_id": row.get("host_id"),
                        "action": remediation.get("action"),
                        "target_host": remediation.get("target_host"),
                        "interface_name": remediation.get("interface_name"),
                        "executed": False,
                        "success": True,
                        "mode": "dry_run",
                    }
                )

        escalation_events: list[dict[str, Any]] = []
        if settings.auto_remediation_notify_admin_on_persistent:
            escalate_after_seconds = max(60, int(settings.auto_remediation_escalate_after_seconds))
            escalate_after_attempts = max(1, int(settings.auto_remediation_escalate_after_attempts))
            now_mono = time.monotonic()
            rearm_seconds = max(300, escalate_after_seconds)

            with _AUTO_REMEDIATION_LOCK:
                tracker_rows = [dict(row) for row in _PERSISTENT_PROBLEMS.values()]

            for tracker in tracker_rows:
                signature = str(tracker.get("signature") or "")
                if not signature or signature not in active_signatures:
                    continue

                attempts = int(tracker.get("attempt_count") or 0)
                first_seen_mono = float(tracker.get("first_seen_monotonic") or now_mono)
                elapsed = max(0, int(round(now_mono - first_seen_mono)))
                last_escalated_mono_raw = tracker.get("last_escalated_monotonic")
                last_escalated_mono = float(last_escalated_mono_raw) if last_escalated_mono_raw is not None else None

                should_escalate = (
                    attempts >= escalate_after_attempts
                    and elapsed >= escalate_after_seconds
                    and (
                        last_escalated_mono is None
                        or (now_mono - last_escalated_mono) >= rearm_seconds
                    )
                )
                if not should_escalate:
                    continue

                source_candidate = candidate_by_signature.get(signature) or {}
                remediation = dict(source_candidate.get("remediation") or {})
                alert_payload = {
                    "signature": signature,
                    "host": tracker.get("host"),
                    "category": tracker.get("category"),
                    "fault_id": tracker.get("fault_id"),
                    "interface_name": tracker.get("interface_name"),
                    "attempt_count": attempts,
                    "elapsed_seconds": elapsed,
                    "first_seen_at": tracker.get("first_seen_at"),
                    "last_seen_at": tracker.get("last_seen_at"),
                    "last_reason": tracker.get("last_reason") or remediation.get("reason"),
                    "recommended_action": remediation.get("action"),
                    "open_problems": source_candidate.get("open_problems") or [],
                }

                notify_result = self.admin_alert_service.notify_persistent_problem(alert=alert_payload)
                escalation_event = {
                    "signature": signature,
                    "alert": alert_payload,
                    "notify_result": notify_result,
                }
                escalation_events.append(escalation_event)
                self._record_history(
                    {
                        "event_type": "admin_escalation",
                        "signature": signature,
                        "host": tracker.get("host"),
                        "category": tracker.get("category"),
                        "attempt_count": attempts,
                        "elapsed_seconds": elapsed,
                        "notify_result": notify_result,
                    }
                )

                with _AUTO_REMEDIATION_LOCK:
                    row = _PERSISTENT_PROBLEMS.get(signature)
                    if row is not None:
                        row["last_escalated_at"] = _utcnow_iso()
                        row["last_escalated_monotonic"] = now_mono
                        row["escalation_count"] = int(row.get("escalation_count") or 0) + 1

        success_count = sum(1 for item in executed_actions if bool(item.get("success")))
        failure_count = sum(1 for item in executed_actions if not bool(item.get("success")))

        return {
            "started_at": _utcnow_iso(),
            "execute": bool(execute),
            "skipped_reason": skipped_reason,
            "plan_count": int(plan.get("count") or 0),
            "actionable_count": int(plan.get("actionable_count") or 0),
            "selected_actions_count": len(selected),
            "success_count": success_count,
            "failure_count": failure_count,
            "escalation_count": len(escalation_events),
            "escalations": escalation_events,
            "actions": executed_actions,
            "plan": plan,
        }
