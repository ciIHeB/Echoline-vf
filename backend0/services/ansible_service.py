from __future__ import annotations

from typing import Any

import requests
from requests import RequestException

from config import settings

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


class AnsibleService:
    """Client wrapper for Linux-hosted Ansible API."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        resolved_base = str(base_url or settings.ansible_api_url).strip().rstrip("/")
        if not resolved_base:
            raise ValueError("ANSIBLE_API_URL is empty")

        self.base_url = resolved_base
        self.timeout_seconds = int(timeout_seconds or settings.ansible_timeout_seconds)
        self.session = requests.Session()

    def healthcheck(self) -> dict[str, Any]:
        checks: list[tuple[str, str]] = [
            ("GET", "/health"),
            ("GET", "/api/health"),
            ("OPTIONS", "/api/repair/interface"),
            ("GET", "/"),
        ]
        last_error: Exception | None = None

        for method, path in checks:
            try:
                response = self.session.request(
                    method=method,
                    url=f"{self.base_url}{path}",
                    timeout=self.timeout_seconds,
                )
                # Some Ansible API bridges do not expose /health. A non-5xx response
                # still proves the server is reachable.
                if response.status_code >= 500:
                    continue

                try:
                    payload: Any = response.json()
                except Exception:
                    payload = {"text": response.text}
                return {
                    "reachable": True,
                    "method": method,
                    "endpoint": path,
                    "status_code": response.status_code,
                    "response": payload,
                }
            except RequestException as exc:
                last_error = exc

        if last_error is not None:
            raise RuntimeError(f"Ansible API healthcheck failed: {last_error}")
        raise RuntimeError("Ansible API healthcheck failed: no reachable endpoint")

    def repair_interface(self, target_host: str, interface_name: str) -> dict[str, Any]:
        host = str(target_host or "").strip()
        interface = _expand_interface_name_for_ansible(interface_name)

        if not host:
            raise ValueError("target_host is required")
        if not interface:
            raise ValueError("interface_name is required")
        if host.lower() == "string":
            raise ValueError("target_host cannot be 'string'; provide real inventory host name")

        payload = {
            "target_host": host,
            "interface_name": interface,
        }

        try:
            response = self.session.post(
                f"{self.base_url}/api/repair/interface",
                json=payload,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            data = response.json()

            stderr_text = str(data.get("stderr") or "").lower() if isinstance(data, dict) else ""
            stdout_text = str(data.get("stdout") or "").lower() if isinstance(data, dict) else ""

            if (
                "could not match supplied host pattern" in stderr_text
                or "skipping: no hosts matched" in stdout_text
            ):
                raise ValueError(
                    f"No host matched target_host='{host}'. Check Ansible inventory host name."
                )

            if isinstance(data, dict):
                if data.get("success") is False:
                    raise RuntimeError(str(data.get("error") or "Ansible playbook failed"))
                if data.get("error"):
                    raise RuntimeError(str(data.get("error")))

            return data
        except RequestException as exc:
            detail = str(exc)
            if getattr(exc, "response", None) is not None:
                try:
                    detail = str(exc.response.json())
                except Exception:
                    detail = exc.response.text or detail
            raise RuntimeError(f"Ansible API request failed: {detail}") from exc
