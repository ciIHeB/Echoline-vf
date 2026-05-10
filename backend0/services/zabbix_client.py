import re
from typing import Any

import requests

from config import ZABBIX_PASSWORD, ZABBIX_URL, ZABBIX_USER


class ZabbixClient:
    def __init__(self) -> None:
        self.auth_token = None

    def _call(self, method: str, params: Any, request_id: int = 1):
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
            "id": request_id,
        }

        if self.auth_token:
            payload["auth"] = self.auth_token

        response = requests.post(ZABBIX_URL, json=payload, timeout=15)
        response.raise_for_status()
        data = response.json()

        if "error" in data:
            raise RuntimeError(f"Zabbix API error: {data['error']}")

        return data["result"]

    def login(self) -> str:
        result = self._call(
            "user.login",
            {
                "username": ZABBIX_USER,
                "password": ZABBIX_PASSWORD,
            },
            request_id=1,
        )
        self.auth_token = result
        return result

    @staticmethod
    def _norm(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", str(value or "").strip().lower())

    def _pick_id_by_name(
        self,
        rows: list[dict[str, Any]],
        *,
        id_field: str,
        name_fields: list[str],
        preferred_names: list[str],
        preferred_tokens: list[str],
        strict: bool = False,
    ) -> str | None:
        def row_names(row: dict[str, Any]) -> list[str]:
            result = []
            for field in name_fields:
                value = str(row.get(field) or "").strip()
                if value:
                    result.append(value)
            return result

        preferred_norm = [self._norm(name) for name in preferred_names if str(name or "").strip()]
        token_norm = [self._norm(token) for token in preferred_tokens if str(token or "").strip()]

        for target in preferred_norm:
            if not target:
                continue
            for row in rows:
                for candidate in row_names(row):
                    if self._norm(candidate) == target:
                        value = str(row.get(id_field) or "").strip()
                        if value:
                            return value

        for target in preferred_norm:
            if not target:
                continue
            for row in rows:
                for candidate in row_names(row):
                    candidate_norm = self._norm(candidate)
                    if target in candidate_norm or candidate_norm in target:
                        value = str(row.get(id_field) or "").strip()
                        if value:
                            return value

        for token in token_norm:
            if not token:
                continue
            for row in rows:
                for candidate in row_names(row):
                    candidate_norm = self._norm(candidate)
                    if token in candidate_norm:
                        value = str(row.get(id_field) or "").strip()
                        if value:
                            return value

        if strict:
            return None

        for row in rows:
            value = str(row.get(id_field) or "").strip()
            if value:
                return value

        return None

    def get_host_groups(self) -> list[dict[str, Any]]:
        candidates = [
            {
                "output": ["groupid", "name"],
                "sortfield": "name",
            },
            {
                "output": ["groupid", "name"],
            },
            {
                "output": "extend",
            },
        ]

        last_error: RuntimeError | None = None
        for params in candidates:
            try:
                result = self._call("hostgroup.get", params, request_id=12)
                if isinstance(result, list):
                    return result
            except RuntimeError as exc:
                last_error = exc
                continue

        if last_error is not None:
            raise last_error

        return []

    def get_templates(self) -> list[dict[str, Any]]:
        candidates = [
            {
                "output": ["templateid", "host", "name"],
                "sortfield": "name",
            },
            {
                "output": ["templateid", "host", "name"],
            },
            {
                "output": "extend",
            },
        ]

        last_error: RuntimeError | None = None
        for params in candidates:
            try:
                result = self._call("template.get", params, request_id=13)
                if isinstance(result, list):
                    return result
            except RuntimeError as exc:
                last_error = exc
                continue

        if last_error is not None:
            raise last_error

        return []

    def _resolve_group_id(self, role: str, group_name: str | None = None) -> str:
        groups = self.get_host_groups()
        if not groups:
            raise RuntimeError("No host groups returned by Zabbix")

        role_norm = str(role or "unknown").strip().lower()
        role_candidates: dict[str, tuple[list[str], list[str]]] = {
            "switch": (["Network/Switchers", "Switches", "network devices"], ["switch"]),
            "router": (["Network/Routers", "Routers", "network devices"], ["router"]),
            "server": (["Servers/Linux", "Linux servers", "Servers"], ["linux", "server"]),
            "pc": (["Clients/PCs", "computer", "Clients"], ["pc", "client", "computer"]),
            "unknown": (["Discovered hosts", "Virtual machines"], ["discover", "virtual"]),
        }

        if group_name and str(group_name).strip():
            selected = self._pick_id_by_name(
                groups,
                id_field="groupid",
                name_fields=["name"],
                preferred_names=[group_name],
                preferred_tokens=[],
                strict=True,
            )
            if selected is None:
                raise RuntimeError(f"Zabbix host group not found: {group_name}")
            return selected

        preferred_names, preferred_tokens = role_candidates.get(role_norm, role_candidates["unknown"])
        selected = self._pick_id_by_name(
            groups,
            id_field="groupid",
            name_fields=["name"],
            preferred_names=preferred_names,
            preferred_tokens=preferred_tokens,
            strict=False,
        )
        if selected is None:
            raise RuntimeError("Could not resolve a host group for creation")
        return selected

    def _resolve_template_ids(self, role: str, template_name: str | None = None) -> list[str]:
        templates = self.get_templates()
        if not templates:
            return []

        role_norm = str(role or "unknown").strip().lower()
        role_candidates: dict[str, tuple[list[str], list[str]]] = {
            "switch": (["Cisco IOS by SNMP", "Network Generic Device by SNMP"], ["cisco", "snmp"]),
            "router": (["Cisco IOS by SNMP", "Network Generic Device by SNMP"], ["cisco", "snmp"]),
            "server": (["Linux by Zabbix agent"], ["linux", "agent"]),
            "pc": (["Linux by Zabbix agent"], ["linux", "agent", "pc"]),
            "unknown": ([], []),
        }

        if template_name and str(template_name).strip():
            selected = self._pick_id_by_name(
                templates,
                id_field="templateid",
                name_fields=["name", "host"],
                preferred_names=[template_name],
                preferred_tokens=[],
                strict=True,
            )
            if selected is None:
                raise RuntimeError(f"Zabbix template not found: {template_name}")
            return [selected]

        preferred_names, preferred_tokens = role_candidates.get(role_norm, role_candidates["unknown"])
        if not preferred_names and not preferred_tokens:
            return []

        selected = self._pick_id_by_name(
            templates,
            id_field="templateid",
            name_fields=["name", "host"],
            preferred_names=preferred_names,
            preferred_tokens=preferred_tokens,
            strict=True,
        )
        if selected is None:
            return []
        return [selected]

    @staticmethod
    def _build_interface_payload(
        role: str,
        ip_address: str | None,
        dns: str | None,
        port: str | None,
        monitor_via: str,
        snmp_community: str | None,
    ) -> tuple[dict[str, Any], dict[str, Any] | None, list[dict[str, str]]]:
        role_norm = str(role or "unknown").strip().lower()
        monitor_mode = str(monitor_via or "auto").strip().lower()
        if monitor_mode not in {"auto", "snmp", "agent"}:
            monitor_mode = "auto"

        if monitor_mode == "auto":
            monitor_mode = "snmp" if role_norm in {"switch", "router"} else "agent"

        ip_clean = str(ip_address or "").strip()
        dns_clean = str(dns or "").strip()
        use_ip = bool(ip_clean)

        if not use_ip and not dns_clean:
            raise ValueError("Either ip_address or dns must be provided")

        macros: list[dict[str, str]] = []
        if monitor_mode == "snmp":
            community = str(snmp_community or "public").strip() or "public"
            macros = [{"macro": "{$SNMP_COMMUNITY}", "value": community}]
            interface_with_details = {
                "type": 2,
                "main": 1,
                "useip": 1 if use_ip else 0,
                "ip": ip_clean if use_ip else "",
                "dns": "" if use_ip else dns_clean,
                "port": str(port or "161"),
                "details": {
                    "version": 2,
                    "community": "{$SNMP_COMMUNITY}",
                    "bulk": 1,
                },
            }
            interface_fallback = {
                "type": 2,
                "main": 1,
                "useip": 1 if use_ip else 0,
                "ip": ip_clean if use_ip else "",
                "dns": "" if use_ip else dns_clean,
                "port": str(port or "161"),
            }
            return interface_with_details, interface_fallback, macros

        interface_agent = {
            "type": 1,
            "main": 1,
            "useip": 1 if use_ip else 0,
            "ip": ip_clean if use_ip else "",
            "dns": "" if use_ip else dns_clean,
            "port": str(port or "10050"),
        }
        return interface_agent, None, macros

    def create_host(
        self,
        *,
        host: str,
        name: str | None = None,
        ip_address: str | None = None,
        dns: str | None = None,
        port: str | None = None,
        role: str = "unknown",
        monitor_via: str = "auto",
        group_name: str | None = None,
        template_name: str | None = None,
        snmp_community: str | None = None,
        location: str | None = None,
    ) -> dict[str, Any]:
        technical_host = str(host or "").strip()
        if not technical_host:
            raise ValueError("host is required")

        display_name = str(name or technical_host).strip() or technical_host
        role_norm = str(role or "unknown").strip().lower() or "unknown"
        location_norm = str(location or "").strip()

        group_id = self._resolve_group_id(role=role_norm, group_name=group_name)
        template_ids = self._resolve_template_ids(role=role_norm, template_name=template_name)
        interface_primary, interface_fallback, macros = self._build_interface_payload(
            role=role_norm,
            ip_address=ip_address,
            dns=dns,
            port=port,
            monitor_via=monitor_via,
            snmp_community=snmp_community,
        )

        host_tags: list[dict[str, str]] = [
            {"tag": "role", "value": role_norm},
        ]
        if location_norm:
            host_tags.append({"tag": "location", "value": location_norm})

        payload = {
            "host": technical_host,
            "name": display_name,
            "groups": [{"groupid": group_id}],
            "interfaces": [interface_primary],
            "status": 0,
            "tags": host_tags,
        }
        if template_ids:
            payload["templates"] = [{"templateid": tid} for tid in template_ids]
        if macros:
            payload["macros"] = macros

        def clone(base: dict[str, Any]) -> dict[str, Any]:
            out: dict[str, Any] = {}
            for key, value in base.items():
                if isinstance(value, list):
                    out[key] = [dict(item) if isinstance(item, dict) else item for item in value]
                elif isinstance(value, dict):
                    out[key] = dict(value)
                else:
                    out[key] = value
            return out

        candidates: list[dict[str, Any]] = [clone(payload)]

        if interface_fallback is not None:
            p = clone(payload)
            p["interfaces"] = [interface_fallback]
            candidates.append(p)

        p = clone(payload)
        p.pop("macros", None)
        candidates.append(p)

        if interface_fallback is not None:
            p = clone(payload)
            p.pop("macros", None)
            p["interfaces"] = [interface_fallback]
            candidates.append(p)

        p = clone(payload)
        p.pop("tags", None)
        p.pop("macros", None)
        candidates.append(p)

        p = {
            "host": technical_host,
            "groups": [{"groupid": group_id}],
            "interfaces": [interface_fallback or interface_primary],
        }
        candidates.append(p)

        last_error: RuntimeError | None = None
        for idx, params in enumerate(candidates, start=1):
            try:
                return self._call("host.create", params, request_id=20 + idx)
            except RuntimeError as exc:
                last_error = exc
                continue

        if last_error is not None:
            raise last_error
        raise RuntimeError("Failed to create host in Zabbix")

    def get_hosts(self):
        candidates = [
            {
                "output": [
                    "hostid",
                    "host",
                    "name",
                    "status",
                    "available",
                    "snmp_available",
                ],
                "selectInterfaces": ["ip", "dns", "port", "type", "available"],
                "selectTags": "extend",
                "selectHostGroups": ["groupid", "name"],
                "selectParentTemplates": ["templateid", "name"],
            },
            # Compatibility fallback for older Zabbix versions that use selectGroups.
            {
                "output": [
                    "hostid",
                    "host",
                    "name",
                    "status",
                    "available",
                    "snmp_available",
                ],
                "selectInterfaces": ["ip", "dns", "port", "type", "available"],
                "selectTags": "extend",
                "selectGroups": ["groupid", "name"],
                "selectParentTemplates": ["templateid", "name"],
            },
            # Last-resort compatibility fallback with minimal output fields.
            {
                "output": ["hostid", "host", "name"],
                "selectInterfaces": ["ip", "dns", "port", "type", "available"],
                "selectTags": "extend",
                "selectGroups": ["groupid", "name"],
                "selectParentTemplates": ["templateid", "name"],
            },
        ]

        last_error: RuntimeError | None = None
        for params in candidates:
            try:
                return self._call("host.get", params, request_id=2)
            except RuntimeError as exc:
                last_error = exc
                continue

        if last_error is not None:
            raise last_error

        return []

    def get_host_by_name(self, host_name: str):
        result = self._call(
            "host.get",
            {
                "output": ["hostid", "host", "name"],
                "filter": {"host": [host_name]},
                "selectInterfaces": ["ip", "dns", "port"],
            },
            request_id=3,
        )
        return result[0] if result else None

    def get_host_by_id(self, host_id: str):
        normalized = str(host_id or "").strip()
        if not normalized:
            return None

        result = self._call(
            "host.get",
            {
                "output": ["hostid", "host", "name"],
                "hostids": [normalized],
                "selectInterfaces": ["ip", "dns", "port"],
            },
            request_id=31,
        )
        return result[0] if result else None

    def delete_host(
        self,
        *,
        host_id: str | None = None,
        host_name: str | None = None,
    ) -> dict[str, Any]:
        resolved_host_id = str(host_id or "").strip()

        if not resolved_host_id and host_name:
            matched = self.get_host_by_name(host_name)
            if matched:
                resolved_host_id = str(matched.get("hostid") or "").strip()

        if not resolved_host_id:
            raise RuntimeError("Unable to resolve host id for deletion")

        result = self._call("host.delete", [resolved_host_id], request_id=32)
        host_ids = result.get("hostids") if isinstance(result, dict) else [resolved_host_id]
        return {
            "hostids": host_ids or [resolved_host_id],
            "resolved_host_id": resolved_host_id,
        }

    def get_items(self, host_id: str):
        return self._call(
            "item.get",
            {
                "output": [
                    "itemid",
                    "name",
                    "key_",
                    "lastvalue",
                    "lastclock",
                    "value_type",
                    "delay",
                    "status",
                    "state",
                    "flags",
                    "type",
                    "error",
                ],
                "selectTags": "extend",
                "hostids": host_id,
                "sortfield": "name",
            },
            request_id=4,
        )

    def get_item_by_key(self, host_id: str, item_key: str):
        result = self._call(
            "item.get",
            {
                "output": ["itemid", "name", "key_", "value_type"],
                "hostids": host_id,
                "filter": {"key_": [item_key]},
            },
            request_id=5,
        )
        return result[0] if result else None

    def get_history(self, item_id: str, value_type: int, time_from: int, time_till: int, limit: int = 1000):
        return self._call(
            "history.get",
            {
                "output": "extend",
                "history": value_type,
                "itemids": [item_id],
                "time_from": time_from,
                "time_till": time_till,
                "sortfield": "clock",
                "sortorder": "ASC",
                "limit": limit,
            },
            request_id=6,
        )

    def get_items_by_keys(self, host_id: str, item_keys: list[str]) -> list[dict]:
        """Batch fetch multiple items by key in a single API call."""
        return self._call(
            "item.get",
            {
                "output": ["itemid", "name", "key_", "lastvalue", "value_type"],
                "hostids": host_id,
                "filter": {"key_": item_keys},
                "monitored": True,
            },
            request_id=7,
        )

    def get_active_problems(self, host_id: str | None = None) -> list[dict]:
        """
        Fetch active problems via problem.get using version-compatible candidates.

        Important:
          - Do not use unsupported parameters like selectHosts.
          - Keep host filtering with hostids when provided.
        """
        base_params: dict = {
            "sortfield": "eventid",
            "sortorder": "DESC",
        }
        if host_id:
            base_params["hostids"] = host_id

        candidates = [
            {
                "output": [
                    "eventid",
                    "objectid",
                    "name",
                    "severity",
                    "clock",
                    "acknowledged",
                    "r_eventid",
                    "r_clock",
                ],
                "selectTags": "extend",
                "recent": False,
            },
            {
                "output": [
                    "eventid",
                    "name",
                    "severity",
                    "clock",
                    "acknowledged",
                    "r_eventid",
                    "r_clock",
                ],
                "selectTags": "extend",
                "recent": False,
            },
            {
                "output": "extend",
                "selectTags": "extend",
                "recent": False,
            },
            # Fallback when "recent" is not accepted by older versions.
            {
                "output": [
                    "eventid",
                    "objectid",
                    "name",
                    "severity",
                    "clock",
                    "acknowledged",
                    "r_eventid",
                    "r_clock",
                ],
                "selectTags": "extend",
            },
            {
                "output": [
                    "eventid",
                    "name",
                    "severity",
                    "clock",
                    "acknowledged",
                    "r_eventid",
                    "r_clock",
                ],
                "selectTags": "extend",
            },
            {
                "output": "extend",
                "selectTags": "extend",
            },
        ]

        last_error: RuntimeError | None = None
        for candidate in candidates:
            params = dict(base_params)
            params.update(candidate)
            try:
                return self._call("problem.get", params, request_id=8)
            except RuntimeError as exc:
                last_error = exc
                continue

        if last_error is not None:
            raise last_error

        return []

    def get_triggers(self, host_id: str) -> list[dict]:
        """
        Fetch all triggers for a host and their current state via trigger.get.
        Returns: [{triggerid, description, priority, value (0=OK,1=PROBLEM), lastchange}]
        """
        return self._call(
            "trigger.get",
            {
                "output": ["triggerid", "description", "priority", "value", "lastchange", "error"],
                "hostids": host_id,
                "monitored": True,
                "active": True,
                "sortfield": "priority",
                "sortorder": "DESC",
            },
            request_id=9,
        )

    def get_recent_events(
        self,
        host_id: str,
        limit: int = 20,
        time_from: int | None = None,
    ) -> list[dict]:
        """
        Fetch recent trigger events for a host via event.get.
        Returns: [{eventid, name, severity, clock, value (0=OK, 1=PROBLEM)}]
        """
        params: dict = {
            "output": ["eventid", "name", "severity", "clock", "value", "acknowledged", "r_eventid"],
            "hostids": host_id,
            "source": 0,  # trigger events only
            "object": 0,  # trigger object type
            "sortfield": "clock",
            "sortorder": "DESC",
            "limit": limit,
        }
        if time_from:
            params["time_from"] = time_from

        return self._call("event.get", params, request_id=10)

    def get_zabbix_trends(
        self,
        item_id: str,
        value_type: int,
        time_from: int,
        time_till: int,
    ) -> list[dict]:
        """
        Fetch hourly trend aggregates from Zabbix via trend.get.
        Returns: [{itemid, clock, num, value_min, value_avg, value_max}]
        """
        return self._call(
            "trend.get",
            {
                "output": "extend",
                "itemids": [item_id],
                "time_from": time_from,
                "time_till": time_till,
                "sortfield": "clock",
                "sortorder": "ASC",
            },
            request_id=11,
        )
