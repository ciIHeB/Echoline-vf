from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json
import logging
from typing import Any

import requests

from config import settings

logger = logging.getLogger(__name__)

_HISTORY_FILE = Path(__file__).resolve().parent.parent / "storage" / "admin_alert_history.jsonl"


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AdminAlertService:
    def __init__(self) -> None:
        self._session = requests.Session()

    def _append_history(self, payload: dict[str, Any]) -> None:
        try:
            _HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
            with _HISTORY_FILE.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(payload, ensure_ascii=True) + "\n")
        except Exception:
            logger.exception("Failed to append admin alert history")

    def notify_persistent_problem(self, *, alert: dict[str, Any]) -> dict[str, Any]:
        now = _utcnow_iso()
        webhook_url = str(settings.admin_alert_webhook_url or "").strip()
        timeout = max(3, int(settings.admin_alert_timeout_seconds))

        payload = {
            "type": "auto_remediation_persistent_problem",
            "generated_at": now,
            "alert": alert,
        }

        if not webhook_url:
            result = {
                "sent": False,
                "reason": "ADMIN_ALERT_WEBHOOK_URL not configured",
                "generated_at": now,
            }
            self._append_history(
                {
                    "generated_at": now,
                    "status": "not_sent",
                    "reason": result["reason"],
                    "alert": alert,
                }
            )
            logger.warning("[AdminAlert] %s | host=%s category=%s", result["reason"], alert.get("host"), alert.get("category"))
            return result

        try:
            response = self._session.post(
                webhook_url,
                json=payload,
                timeout=timeout,
            )
            response.raise_for_status()
            result = {
                "sent": True,
                "status_code": response.status_code,
                "generated_at": now,
            }
            self._append_history(
                {
                    "generated_at": now,
                    "status": "sent",
                    "status_code": response.status_code,
                    "alert": alert,
                }
            )
            return result
        except Exception as exc:
            result = {
                "sent": False,
                "reason": str(exc),
                "generated_at": now,
            }
            self._append_history(
                {
                    "generated_at": now,
                    "status": "failed",
                    "reason": str(exc),
                    "alert": alert,
                }
            )
            logger.exception("[AdminAlert] Failed to notify admin")
            return result
