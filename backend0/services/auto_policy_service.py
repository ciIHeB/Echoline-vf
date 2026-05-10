from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
import json
from typing import Any


_STORE_LOCK = Lock()
_STORE_PATH = Path(__file__).resolve().parent.parent / "storage" / "auto_policy_store.json"

MODE_AUTO_ALWAYS = "auto_always"
MODE_IGNORED = "ignored"
VALID_MODES = {MODE_AUTO_ALWAYS, MODE_IGNORED}


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_host(host: str | None) -> str:
    return str(host or "").strip().lower()


def _normalize_category(category: str | None) -> str:
    return str(category or "").strip().upper()


def _rule_key(host: str, category: str) -> str:
    return f"{host}|{category}"


class AutoPolicyService:
    """
    Persistent policy store for host/category auto decisions.

    Modes:
      - auto_always: always attempt auto-remediation for this host+category
      - ignored: never auto-remediate this host+category
    """

    def _default_payload(self) -> dict[str, Any]:
        return {
            "version": 1,
            "updated_at": _utcnow_iso(),
            "rules": {},
        }

    def _read_payload(self) -> dict[str, Any]:
        if not _STORE_PATH.exists():
            return self._default_payload()

        try:
            payload = json.loads(_STORE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return self._default_payload()

        if not isinstance(payload, dict):
            return self._default_payload()
        rules = payload.get("rules")
        if not isinstance(rules, dict):
            payload["rules"] = {}
        return payload

    def _write_payload(self, payload: dict[str, Any]) -> None:
        _STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload["updated_at"] = _utcnow_iso()
        _STORE_PATH.write_text(
            json.dumps(payload, indent=2, ensure_ascii=True),
            encoding="utf-8",
        )

    def list_rules(self) -> list[dict[str, Any]]:
        with _STORE_LOCK:
            payload = self._read_payload()
            rules = payload.get("rules") or {}
            if not isinstance(rules, dict):
                return []

            rows: list[dict[str, Any]] = []
            for key, value in rules.items():
                if not isinstance(value, dict):
                    continue
                mode = str(value.get("mode") or "").strip().lower()
                if mode not in VALID_MODES:
                    continue
                host = _normalize_host(value.get("host"))
                category = _normalize_category(value.get("category"))
                if not host or not category:
                    continue
                rows.append(
                    {
                        "key": str(key),
                        "host": host,
                        "category": category,
                        "mode": mode,
                        "updated_at": str(value.get("updated_at") or ""),
                        "updated_by": str(value.get("updated_by") or "system"),
                    }
                )

            rows.sort(key=lambda row: (row["host"], row["category"]))
            return rows

    def get_mode(self, *, host: str | None, category: str | None) -> str | None:
        normalized_host = _normalize_host(host)
        normalized_category = _normalize_category(category)
        if not normalized_host or not normalized_category:
            return None
        rule_id = _rule_key(normalized_host, normalized_category)

        with _STORE_LOCK:
            payload = self._read_payload()
            rules = payload.get("rules") or {}
            row = rules.get(rule_id)
            if not isinstance(row, dict):
                return None
            mode = str(row.get("mode") or "").strip().lower()
            if mode not in VALID_MODES:
                return None
            return mode

    def set_mode(
        self,
        *,
        host: str | None,
        category: str | None,
        mode: str,
        updated_by: str = "api",
    ) -> dict[str, Any]:
        normalized_host = _normalize_host(host)
        normalized_category = _normalize_category(category)
        normalized_mode = str(mode or "").strip().lower()
        if normalized_mode == "always":
            normalized_mode = MODE_AUTO_ALWAYS
        elif normalized_mode in {"ignore", "ignored_rule"}:
            normalized_mode = MODE_IGNORED
        if normalized_mode not in VALID_MODES:
            raise ValueError(f"Invalid mode '{mode}'. Valid modes: {sorted(VALID_MODES)}")
        if not normalized_host:
            raise ValueError("host is required")
        if not normalized_category:
            raise ValueError("category is required")

        rule_id = _rule_key(normalized_host, normalized_category)
        now = _utcnow_iso()
        row = {
            "host": normalized_host,
            "category": normalized_category,
            "mode": normalized_mode,
            "updated_at": now,
            "updated_by": str(updated_by or "api").strip() or "api",
        }

        with _STORE_LOCK:
            payload = self._read_payload()
            rules = payload.setdefault("rules", {})
            if not isinstance(rules, dict):
                rules = {}
                payload["rules"] = rules
            rules[rule_id] = row
            self._write_payload(payload)

        return {
            "key": rule_id,
            **row,
        }

    def remove_mode(self, *, host: str | None, category: str | None) -> bool:
        normalized_host = _normalize_host(host)
        normalized_category = _normalize_category(category)
        if not normalized_host or not normalized_category:
            return False
        rule_id = _rule_key(normalized_host, normalized_category)

        with _STORE_LOCK:
            payload = self._read_payload()
            rules = payload.get("rules")
            if not isinstance(rules, dict):
                return False
            existed = rule_id in rules
            if existed:
                del rules[rule_id]
                self._write_payload(payload)
            return existed
