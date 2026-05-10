from __future__ import annotations

import json
import re
from pathlib import Path
from threading import Lock
from typing import Any

import pandas as pd
from joblib import load

from services.ingestion_filtering import infer_metric_family


_BASE_FEATURES: list[str] = [
    "host",
    "agent_available",
    "cpu_load",
    "cpu_util_pct",
    "if_errors_in",
    "if_errors_out",
    "if_status",
    "memory",
    "net_in",
    "net_out",
    "ping_available",
    "ping_loss_pct",
    "ping_response_sec",
    "uptime",
]

_NUMERIC_BASE_FEATURES: list[str] = [
    feature
    for feature in _BASE_FEATURES
    if feature != "host"
]

_FEATURE_FAMILY_PRIORITY: dict[str, list[str]] = {
    "agent_available": ["availability_agent"],
    "cpu_load": ["cpu_load_avg1"],
    "cpu_util_pct": ["cpu_utilization"],
    "if_errors_in": ["interface_errors_in"],
    "if_errors_out": ["interface_errors_out"],
    "if_status": ["interface_oper_status", "interface_admin_status"],
    "memory": ["memory_utilization", "memory_used", "memory_available", "memory_total"],
    "net_in": ["interface_traffic_in"],
    "net_out": ["interface_traffic_out"],
    "ping_available": ["ping"],
    "ping_loss_pct": ["ping_loss"],
    "ping_response_sec": ["ping_rtt"],
    "uptime": ["system_uptime", "system_uptime_network", "system_uptime_hardware"],
}

_NON_CRITICAL_PROBLEM_KEYWORDS: tuple[str, ...] = (
    "system name has changed",
    "has changed",
    "in half-duplex mode",
    "half-duplex",
    "template has changed",
    "metadata changed",
)

_NETWORK_WARNING_PROBLEM_KEYWORDS: tuple[str, ...] = (
    "in half-duplex mode",
    "half-duplex",
)

_INTERFACE_NAME_RE = re.compile(
    r"\binterface\s+([a-z]+[0-9]+(?:/[0-9]+)*(?:\.[0-9]+)?)\b",
    flags=re.IGNORECASE,
)
_PEER_HOST_HINT_RES: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bto[_\-\s]?([a-z0-9][a-z0-9_.-]*)\b", flags=re.IGNORECASE),
    re.compile(r"\((?:to[_\-\s]?)?([a-z][a-z0-9_.-]{1,63})\)", flags=re.IGNORECASE),
)

_FINAL_STATUS_VALUES: set[str] = {"normal", "risk_before_problem", "problem"}

_NORMAL_FAULT: dict[str, str] = {
    "fault_id": "F00_NONE",
    "fault_name": "Normal state",
    "cause": "No failure detected",
    "maintenance": "Keep monitoring",
}

_DEFAULT_DECISION_THRESHOLDS: dict[str, float] = {
    "risk_before_problem_min_proba": 0.50,
    "ai_accept_confidence": 0.65,
}


class AITestModelService:
    """
    Lightweight wrapper around the experimental model under:
      backend/first try in ai model/ai_model_output
    """

    def __init__(self, model_output_dir: Path | None = None) -> None:
        base_dir = (
            Path(__file__).resolve().parent.parent
            / "first try in ai model"
            / "ai_model_output"
        )
        self.model_output_dir = model_output_dir or base_dir
        self.model_path = self.model_output_dir / "fault_detection_model.joblib"
        self.encoder_path = self.model_output_dir / "label_encoder.joblib"
        self.metadata_path = self.model_output_dir / "model_metadata.json"

        self._model: Any = None
        self._label_encoder: Any = None
        self._metadata: dict[str, Any] = {}
        self._features: list[str] = []
        self._decision_thresholds: dict[str, float] = dict(_DEFAULT_DECISION_THRESHOLDS)

        self._loaded = False
        self._lock = Lock()

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return

        with self._lock:
            if self._loaded:
                return

            missing = [
                str(path)
                for path in (self.model_path, self.encoder_path, self.metadata_path)
                if not path.exists()
            ]
            if missing:
                raise RuntimeError(
                    "AI test model artifacts are missing. Expected files: "
                    + ", ".join(missing)
                )

            self._model = load(self.model_path)
            self._label_encoder = load(self.encoder_path)

            with self.metadata_path.open("r", encoding="utf-8") as handle:
                self._metadata = json.load(handle)

            self._features = list(self._metadata.get("features") or [])
            if not self._features:
                raise RuntimeError("AI test model metadata does not include features.")

            raw_thresholds = self._metadata.get("decision_thresholds")
            thresholds = dict(_DEFAULT_DECISION_THRESHOLDS)
            if isinstance(raw_thresholds, dict):
                for key, default_value in _DEFAULT_DECISION_THRESHOLDS.items():
                    value = self._to_float(raw_thresholds.get(key))
                    if value is None:
                        thresholds[key] = float(default_value)
                        continue
                    thresholds[key] = float(max(0.0, min(1.0, value)))
            self._decision_thresholds = thresholds

            self._loaded = True

    @staticmethod
    def _to_float(value: Any) -> float | None:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)

        text = str(value).strip()
        if not text:
            return None

        try:
            return float(text)
        except ValueError:
            pass

        # Handle values such as "up (1)" or "status=2".
        matches = re.findall(r"-?\d+(?:\.\d+)?", text)
        if not matches:
            return None
        try:
            return float(matches[-1])
        except ValueError:
            return None

    @staticmethod
    def _normalize_agent_available(value: Any) -> float | None:
        numeric = AITestModelService._to_float(value)
        if numeric is None:
            return None

        # Project convention:
        # 1 = available, 2 = unavailable, 0 = unknown.
        numeric_int = int(round(numeric))
        if numeric_int == 1:
            return 1.0
        if numeric_int == 2:
            return 0.0
        return None

    @staticmethod
    def prepare_nearest_problem(problem_name: str | None) -> str | None:
        text = str(problem_name or "").strip()
        if not text:
            return None

        lowered = text.lower()
        for keyword in _NON_CRITICAL_PROBLEM_KEYWORDS:
            if keyword in lowered:
                return None
        return text

    @staticmethod
    def _is_one_or_null(value: Any) -> bool:
        numeric = AITestModelService._to_float(value)
        if numeric is None:
            return True
        return int(round(numeric)) == 1

    @staticmethod
    def _is_zero_or_null(value: Any) -> bool:
        numeric = AITestModelService._to_float(value)
        if numeric is None:
            return True
        return abs(float(numeric)) <= 1e-9

    @staticmethod
    def _critical_problem_fault(problem_name: str | None) -> dict[str, str] | None:
        text = str(problem_name or "").strip().lower()
        if not text:
            return None

        if "zabbix agent is not available" in text:
            return AITestModelService._annotate_fault_scope(
                {
                "fault_id": "F06_AGENT_FAIL",
                "fault_name": "Zabbix agent unavailable",
                "cause": "Agent is down or machine is unreachable",
                "maintenance": "Check Zabbix agent service, firewall and connectivity",
                },
                problem_name=problem_name,
            )

        if "unavailable by icmp" in text or "host is down" in text:
            return AITestModelService._annotate_fault_scope(
                {
                "fault_id": "F01_HOST_DOWN",
                "fault_name": "Host unreachable",
                "cause": "Connectivity loss or host stopped",
                "maintenance": "Check power, network cable, interface state and ping",
                },
                problem_name=problem_name,
            )

        if "unavailable by snmp" in text:
            return AITestModelService._annotate_fault_scope(
                {
                "fault_id": "F03_SNMP_FAIL",
                "fault_name": "SNMP unavailable",
                "cause": "SNMP service down, ACL issue, wrong community, or mgmt issue",
                "maintenance": "Check SNMP service, ACLs, community and mgmt reachability",
                },
                problem_name=problem_name,
            )

        if "link down" in text or "interface down" in text:
            return AITestModelService._annotate_fault_scope(
                {
                "fault_id": "F02_LINK_DOWN",
                "fault_name": "Interface link down",
                "cause": "Interface disabled or cable disconnected",
                "maintenance": "Check cable, switch port and admin/oper interface status",
                },
                problem_name=problem_name,
            )

        return None

    @staticmethod
    def _network_warning_fault(problem_name: str | None) -> dict[str, str] | None:
        text = str(problem_name or "").strip().lower()
        if not text:
            return None

        if "half-duplex" in text:
            return AITestModelService._annotate_fault_scope(
                {
                "fault_id": "F07_HALF_DUPLEX_WARN",
                "fault_name": "Half-duplex network warning",
                "cause": (
                    "Duplex mismatch can introduce collisions, packet loss and "
                    "throughput degradation"
                ),
                "maintenance": (
                    "Check speed/duplex on both ends, align interface settings and "
                    "prefer full-duplex or auto-negotiation"
                ),
                },
                problem_name=problem_name,
            )

        return None

    @staticmethod
    def _is_network_warning_problem(problem_name: str | None) -> bool:
        text = str(problem_name or "").strip().lower()
        if not text:
            return False
        for keyword in _NETWORK_WARNING_PROBLEM_KEYWORDS:
            if keyword in text:
                return True
        return False

    @staticmethod
    def _extract_interface_name(problem_name: str | None) -> str | None:
        text = str(problem_name or "").strip()
        if not text:
            return None

        match = _INTERFACE_NAME_RE.search(text)
        if not match:
            return None
        return str(match.group(1)).strip()

    @staticmethod
    def _extract_peer_host_hint(problem_name: str | None) -> str | None:
        text = str(problem_name or "").strip()
        if not text:
            return None

        for pattern in _PEER_HOST_HINT_RES:
            match = pattern.search(text)
            if not match:
                continue
            candidate = str(match.group(1) or "").strip().strip("_-.")
            if not candidate:
                continue
            lowered = candidate.lower()
            if lowered in {"up", "down", "link", "interface", "icmp", "snmp"}:
                continue
            return candidate.upper()

        return None

    @staticmethod
    def _annotate_fault_scope(
        fault: dict[str, str],
        *,
        problem_name: str | None,
    ) -> dict[str, str]:
        fault_id = str(fault.get("fault_id") or "")
        annotated = dict(fault)

        if fault_id in {"F02_LINK_DOWN", "F07_HALF_DUPLEX_WARN"}:
            annotated["fault_scope"] = "interface"
            annotated["impacted_entity"] = "interface"
            interface_name = AITestModelService._extract_interface_name(problem_name)
            if interface_name:
                annotated["interface_name"] = interface_name
            peer_host = AITestModelService._extract_peer_host_hint(problem_name)
            if peer_host:
                annotated["suspected_peer_host"] = peer_host
            return annotated

        if fault_id in {"F01_HOST_DOWN", "F03_SNMP_FAIL", "F06_AGENT_FAIL"}:
            annotated["fault_scope"] = "host"
            annotated["impacted_entity"] = "host"
            return annotated

        annotated["fault_scope"] = "unknown"
        annotated["impacted_entity"] = "unknown"
        return annotated

    def _is_healthy_live_metrics(self, feature_row: dict[str, Any]) -> bool:
        return (
            self._is_one_or_null(feature_row.get("ping_available"))
            and self._is_zero_or_null(feature_row.get("ping_loss_pct"))
            and self._is_one_or_null(feature_row.get("if_status"))
            and self._is_zero_or_null(feature_row.get("if_errors_in"))
            and self._is_zero_or_null(feature_row.get("if_errors_out"))
        )

    def _normalize_prediction_status(self, value: Any) -> str:
        status = str(value or "").strip().lower()
        if status in _FINAL_STATUS_VALUES:
            return status
        return "risk_before_problem"

    @staticmethod
    def _normal_fault() -> dict[str, str]:
        return dict(_NORMAL_FAULT)

    def build_final_decision(
        self,
        *,
        prediction_result: dict[str, Any],
        feature_row: dict[str, Any],
        nearest_problem: str | None,
        raw_problem: str | None = None,
        open_problem_names: list[str] | None = None,
    ) -> dict[str, Any]:
        raw_candidates: list[str] = []
        for candidate in [raw_problem, nearest_problem, *(open_problem_names or [])]:
            text = str(candidate or "").strip()
            if not text or text in raw_candidates:
                continue
            raw_candidates.append(text)

        prepared_candidates: list[str] = []
        for text in raw_candidates:
            prepared = self.prepare_nearest_problem(text)
            if not prepared or prepared in prepared_candidates:
                continue
            prepared_candidates.append(prepared)

        prepared_problem = prepared_candidates[0] if prepared_candidates else None
        raw_problem_text = raw_candidates[0] if raw_candidates else None
        model_prediction = self._normalize_prediction_status(
            prediction_result.get("prediction")
        )
        model_confidence = float(prediction_result.get("confidence") or 0.0)
        model_fault = prediction_result.get("fault")
        if not isinstance(model_fault, dict):
            model_fault = None

        def with_problem_context(decision: dict[str, Any]) -> dict[str, Any]:
            if raw_candidates:
                decision["related_open_problems_count"] = len(raw_candidates)
                decision["related_open_problems"] = raw_candidates[:10]
            return decision

        host_critical_fault: dict[str, str] | None = None
        interface_critical_faults: list[dict[str, str]] = []
        for candidate in prepared_candidates:
            critical_fault = self._critical_problem_fault(candidate)
            if critical_fault is None:
                continue
            fault_scope = str(critical_fault.get("fault_scope") or "").lower()
            if fault_scope == "host" and host_critical_fault is None:
                host_critical_fault = critical_fault
                continue
            if fault_scope == "interface":
                interface_critical_faults.append(critical_fault)

        if host_critical_fault is not None:
            return with_problem_context(
                {
                    "status": "problem",
                    "confidence": 1.0,
                    "source": "zabbix_rule",
                    "reason": "Critical host-level Zabbix problem detected",
                    "fault": host_critical_fault,
                }
            )

        if interface_critical_faults:
            primary_interface_fault = interface_critical_faults[0]
            if len(interface_critical_faults) > 1:
                reason = (
                    "Multiple interface-level outages detected. This may involve peer links; "
                    "verify both ends before classifying as full host outage."
                )
            else:
                reason = (
                    "Interface-level outage detected. This is not necessarily a full host "
                    "outage; verify both ends of the link and the peer host."
                )
            return with_problem_context(
                {
                    "status": "risk_before_problem",
                    "confidence": max(model_confidence, 0.85),
                    "source": "zabbix_rule",
                    "reason": reason,
                    "fault": primary_interface_fault,
                }
            )

        warning_fault: dict[str, str] | None = None
        warning_origin: str | None = None
        for candidate in raw_candidates:
            if not self._is_network_warning_problem(candidate):
                continue
            warning_fault = self._network_warning_fault(candidate)
            if warning_fault is not None:
                warning_origin = candidate
                break

        if warning_fault is not None:
            reason = (
                "Network warning detected (half-duplex). Not a hard outage, "
                "but may cause packet loss, collisions and degraded performance"
            )
            if warning_origin and len(raw_candidates) > 1:
                reason = (
                    "Network warning detected among multiple open problems. Check this warning "
                    "with other active alarms before escalation."
                )
            return with_problem_context(
                {
                    "status": "risk_before_problem",
                    "confidence": max(model_confidence, 0.7),
                    "source": "zabbix_rule",
                    "reason": reason,
                    "fault": warning_fault,
                }
            )

        ai_accept_confidence = float(
            self._decision_thresholds.get(
                "ai_accept_confidence",
                _DEFAULT_DECISION_THRESHOLDS["ai_accept_confidence"],
            )
        )

        if (
            prepared_problem is None
            and model_prediction == "problem"
            and model_confidence < ai_accept_confidence
            and self._is_healthy_live_metrics(feature_row)
        ):
            return with_problem_context(
                {
                    "status": "normal",
                    "confidence": model_confidence,
                    "source": "hybrid_rule",
                    "reason": (
                        "AI predicted problem with low confidence, but live metrics are "
                        "healthy and no critical Zabbix problem exists"
                    ),
                    "fault": self._normal_fault(),
                }
            )

        if model_confidence >= ai_accept_confidence:
            status = model_prediction
            fault = self._normal_fault() if status == "normal" else (model_fault or {
                "fault_id": "F99_OTHER",
                "fault_name": "Other problem",
                "cause": "Problem not automatically classified",
                "maintenance": "Review Zabbix problem details and core monitoring signals",
            })
            return with_problem_context(
                {
                    "status": status,
                    "confidence": model_confidence,
                    "source": "ai",
                    "reason": "AI prediction accepted with sufficient confidence",
                    "fault": fault,
                }
            )

        if model_prediction == "problem":
            return with_problem_context(
                {
                    "status": "risk_before_problem",
                    "confidence": model_confidence,
                    "source": "hybrid_rule",
                    "reason": "AI confidence is low; downgraded problem to risk",
                    "fault": model_fault or {
                        "fault_id": "F99_OTHER",
                        "fault_name": "Other problem",
                        "cause": "Problem not automatically classified",
                        "maintenance": "Review Zabbix problem details and core monitoring signals",
                    },
                }
            )

        status = model_prediction
        return with_problem_context(
            {
                "status": status,
                "confidence": model_confidence,
                "source": "ai",
                "reason": "AI prediction kept; no critical Zabbix rule triggered",
                "fault": self._normal_fault() if status == "normal" else (model_fault or {
                    "fault_id": "F99_OTHER",
                    "fault_name": "Other problem",
                    "cause": "Problem not automatically classified",
                    "maintenance": "Review Zabbix problem details and core monitoring signals",
                }),
            }
        )

    @staticmethod
    def _mean(values: list[float]) -> float | None:
        if not values:
            return None
        return float(sum(values) / len(values))

    @staticmethod
    def _sample_std(values: list[float]) -> float | None:
        if not values:
            return None
        if len(values) == 1:
            return 0.0
        mean_value = float(sum(values) / len(values))
        variance = sum((val - mean_value) ** 2 for val in values) / (len(values) - 1)
        return float(variance ** 0.5)

    def _collect_latest_family_values(
        self,
        latest_values: list[dict[str, Any]],
    ) -> dict[str, list[float]]:
        families: dict[str, list[float]] = {}

        for row in latest_values:
            family = str(row.get("metric_family") or "").strip()
            if not family:
                key = str(row.get("key") or "").strip()
                family = infer_metric_family(key)
            if not family:
                continue

            raw = row.get("last_known_raw_value")
            if raw is None:
                raw = row.get("raw_value")
            if raw is None:
                raw = row.get("last_known_display_value")
            value = self._to_float(raw)
            if value is None:
                continue

            if family == "availability_agent":
                normalized = self._normalize_agent_available(value)
                if normalized is None:
                    continue
                value = normalized

            families.setdefault(family, []).append(value)

        return families

    def _pick_feature_from_latest(
        self,
        feature: str,
        family_values: dict[str, list[float]],
    ) -> float | None:
        candidates = _FEATURE_FAMILY_PRIORITY.get(feature, [])
        for family in candidates:
            values = family_values.get(family) or []

            if feature == "agent_available":
                if not values:
                    continue
                if any(value >= 1.0 for value in values):
                    return 1.0
                if all(value <= 0.0 for value in values):
                    return 0.0
                continue

            mean_value = self._mean(values)
            if mean_value is not None:
                return mean_value
        return None

    def _compute_roll5_features(
        self,
        history_rows: list[dict[str, Any]],
    ) -> dict[str, float | None]:
        feature_clock_values: dict[str, dict[int, list[float]]] = {
            feature: {}
            for feature in _NUMERIC_BASE_FEATURES
        }

        family_to_feature: dict[str, str] = {}
        for feature, families in _FEATURE_FAMILY_PRIORITY.items():
            if feature == "memory":
                # Keep memory rolling stats unit-consistent with memory percentage.
                continue
            for family in families:
                family_to_feature[family] = feature
        family_to_feature["memory_utilization"] = "memory"

        for row in history_rows:
            clock_raw = row.get("clock")
            try:
                clock = int(clock_raw)
            except (TypeError, ValueError):
                continue

            value = self._to_float(row.get("value"))
            if value is None:
                value = self._to_float(row.get("raw_value"))
            if value is None:
                value = self._to_float(row.get("display_value"))
            if value is None:
                continue

            key = str(row.get("key") or "").strip()
            family = infer_metric_family(key)
            feature = family_to_feature.get(family)
            if feature is None:
                continue

            per_clock = feature_clock_values.setdefault(feature, {})
            per_clock.setdefault(clock, []).append(value)

        roll_features: dict[str, float | None] = {}
        for feature in _NUMERIC_BASE_FEATURES:
            per_clock = feature_clock_values.get(feature, {})
            if not per_clock:
                roll_features[f"{feature}_roll5_mean"] = None
                roll_features[f"{feature}_roll5_std"] = None
                continue

            points: list[float] = []
            for clock in sorted(per_clock.keys(), reverse=True):
                mean_point = self._mean(per_clock[clock] or [])
                if mean_point is None:
                    continue
                points.append(mean_point)
                if len(points) >= 5:
                    break

            roll_features[f"{feature}_roll5_mean"] = self._mean(points)
            roll_features[f"{feature}_roll5_std"] = self._sample_std(points)

        return roll_features

    def build_feature_row_from_host(
        self,
        host: dict[str, Any],
        latest_values: list[dict[str, Any]],
        history_rows: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        self._ensure_loaded()

        row: dict[str, Any] = {}
        row["host"] = str(host.get("host") or "").strip()

        family_values = self._collect_latest_family_values(latest_values)

        agent_available = self._normalize_agent_available(host.get("agent_available"))
        if agent_available is None:
            agent_available = self._pick_feature_from_latest(
                feature="agent_available",
                family_values=family_values,
            )
        row["agent_available"] = agent_available

        for feature in _NUMERIC_BASE_FEATURES:
            if feature == "agent_available":
                continue
            row[feature] = self._pick_feature_from_latest(
                feature=feature,
                family_values=family_values,
            )

        if history_rows:
            row.update(self._compute_roll5_features(history_rows))

        return row

    @staticmethod
    def _map_problem_to_fault(nearest_problem: str | None) -> dict[str, str]:
        if nearest_problem is None:
            return {
                "fault_id": "F00_NONE",
                "fault_name": "No detected Zabbix problem",
                "cause": "No failure detected",
                "maintenance": "No action required",
            }

        text = str(nearest_problem).lower()

        if "icmp" in text and ("unavailable" in text or "ping" in text):
            return AITestModelService._annotate_fault_scope(
                {
                "fault_id": "F01_HOST_DOWN",
                "fault_name": "Host unreachable",
                "cause": "Connectivity loss or host stopped",
                "maintenance": "Check power, network cable, interface state and ping",
                },
                problem_name=nearest_problem,
            )

        if "link down" in text or ("interface" in text and "down" in text):
            return AITestModelService._annotate_fault_scope(
                {
                "fault_id": "F02_LINK_DOWN",
                "fault_name": "Interface link down",
                "cause": "Interface disabled or cable disconnected",
                "maintenance": "Check cable, switch port and admin/oper interface status",
                },
                problem_name=nearest_problem,
            )

        if "snmp" in text and ("unavailable" in text or "not available" in text):
            return AITestModelService._annotate_fault_scope(
                {
                "fault_id": "F03_SNMP_FAIL",
                "fault_name": "SNMP unavailable",
                "cause": "SNMP service down, ACL issue, wrong community, or mgmt issue",
                "maintenance": "Check SNMP service, ACLs, community and mgmt reachability",
                },
                problem_name=nearest_problem,
            )

        if "agent" in text and ("unavailable" in text or "not available" in text):
            return AITestModelService._annotate_fault_scope(
                {
                "fault_id": "F06_AGENT_FAIL",
                "fault_name": "Zabbix agent unavailable",
                "cause": "Agent is down or machine is unreachable",
                "maintenance": "Check Zabbix agent service, firewall and connectivity",
                },
                problem_name=nearest_problem,
            )

        return AITestModelService._annotate_fault_scope(
            {
                "fault_id": "F99_OTHER",
                "fault_name": "Other problem",
                "cause": "Problem not automatically classified",
                "maintenance": "Review Zabbix problem details and core monitoring signals",
            },
            problem_name=nearest_problem,
        )

    def status(self) -> dict[str, Any]:
        files = {
            "model": str(self.model_path),
            "encoder": str(self.encoder_path),
            "metadata": str(self.metadata_path),
        }
        existing_files = {
            key: Path(path).exists()
            for key, path in files.items()
        }

        try:
            self._ensure_loaded()
        except Exception as exc:
            return {
                "ready": False,
                "loaded": self._loaded,
                "model_output_dir": str(self.model_output_dir),
                "files": existing_files,
                "error": str(exc),
            }

        return {
            "ready": True,
            "loaded": self._loaded,
            "model_output_dir": str(self.model_output_dir),
            "files": existing_files,
            "feature_count": len(self._features),
            "labels": [str(label) for label in getattr(self._label_encoder, "classes_", [])],
            "decision_thresholds": dict(self._decision_thresholds),
        }

    def predict(
        self,
        data: dict[str, Any],
        nearest_problem: str | None = None,
    ) -> dict[str, Any]:
        self._ensure_loaded()

        row = dict(data or {})
        features = list(self._features)
        expected_set = set(features)
        row_keys = set(row.keys())

        missing_features = sorted(list(expected_set - row_keys))
        extra_features = sorted(list(row_keys - expected_set))

        frame = pd.DataFrame([row]).reindex(columns=features)

        prediction_encoded = self._model.predict(frame)[0]
        prediction_label = str(
            self._label_encoder.inverse_transform([prediction_encoded])[0]
        )

        probability_values = self._model.predict_proba(frame)[0]
        classes = self._label_encoder.classes_
        probabilities = {
            str(label): float(probability)
            for label, probability in zip(classes, probability_values)
        }
        risk_threshold = float(
            self._decision_thresholds.get(
                "risk_before_problem_min_proba",
                _DEFAULT_DECISION_THRESHOLDS["risk_before_problem_min_proba"],
            )
        )
        risk_proba = float(probabilities.get("risk_before_problem", 0.0))
        if risk_proba >= risk_threshold:
            prediction_label = "risk_before_problem"

        confidence = float(probabilities.get(prediction_label, 0.0))

        fault_info = self._map_problem_to_fault(nearest_problem)
        if prediction_label == "normal":
            fault_info = {
                "fault_id": "F00_NONE",
                "fault_name": "Normal state",
                "cause": "No failure detected",
                "maintenance": "Keep monitoring",
            }

        return {
            "prediction": prediction_label,
            "confidence": confidence,
            "probabilities": probabilities,
            "fault": fault_info,
            "model_info": {
                "expected_features_count": len(features),
                "provided_features_count": len(row_keys),
                "missing_features_count": len(missing_features),
                "extra_features_count": len(extra_features),
                "missing_features_sample": missing_features[:20],
                "extra_features_sample": extra_features[:20],
                "decision_thresholds": dict(self._decision_thresholds),
            },
        }
