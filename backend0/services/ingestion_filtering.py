from __future__ import annotations

import re
from typing import Any, Iterable

ROLE_SWITCH = "switch"
ROLE_ROUTER = "router"
ROLE_SERVER = "server"
ROLE_PC = "pc"
ROLE_UNKNOWN = "unknown"

TAG_ROLE_KEYS = {"role", "host_role", "device_role", "category", "type"}

NETWORK_REQUIRED_EXACT_KEYS = {
    "icmpping",
    "icmppingloss",
    "icmppingsec",
    "zabbix[host,snmp,available]",
    "system.name",
}

NETWORK_REQUIRED_PREFIXES = (
    "net.if.adminstatus[",
    "ifadminstatus[",
    "net.if.status[",
    "ifoperstatus[",
    "net.if.in[",
    "net.if.out[",
    "net.if.in.errors[",
    "net.if.out.errors[",
    "net.if.in.discards[",
    "net.if.out.discards[",
    "net.if.speed[",
    "ifhighspeed[",
    "ifspeed[",
    "net.if.type[",
    "iftype[",
    "system.net.uptime[",
    "system.hw.uptime[",
    "system.descr[",
    "system.objectid[",
    "system.location[",
    "system.contact[",
)

NETWORK_OPTIONAL_PREFIXES = (
    "system.cpu.util",
    "vm.memory.util",
    "vm.memory.used",
    "vm.memory.free",
    "sensor.temp",
    "sensor.fans",
    "sensor.psu",
)

LIGHT_REQUIRED_EXACT_KEYS = {
    "agent.ping",
    "zabbix[host,agent,available]",
    "icmpping",
    "icmppingloss",
    "icmppingsec",
    "system.cpu.load[all,avg1]",
    "system.cpu.load[all,avg5]",
    "vm.memory.size[available]",
    "vm.memory.size[total]",
    "vm.memory.utilization",
    "system.uptime",
}

LIGHT_REQUIRED_PREFIXES = (
    "system.cpu.util",
    "net.if.in[",
    "net.if.out[",
    "net.if.status[",
    "ifoperstatus[",
)

UNKNOWN_SAFE_EXACT_KEYS = {
    "icmpping",
    "icmppingloss",
    "icmppingsec",
    "agent.ping",
    "zabbix[host,snmp,available]",
    "zabbix[host,agent,available]",
}

UNKNOWN_SAFE_PREFIXES = (
    "net.if.in[",
    "net.if.out[",
    "net.if.status[",
    "ifoperstatus[",
    "system.net.uptime[",
    "system.hw.uptime[",
)

INTERFACE_KEY_PREFIXES = (
    "net.if.adminstatus[",
    "ifadminstatus[",
    "net.if.in[",
    "net.if.out[",
    "net.if.status[",
    "ifoperstatus[",
    "net.if.in.errors[",
    "net.if.out.errors[",
    "net.if.in.discards[",
    "net.if.out.discards[",
    "net.if.speed[",
    "ifhighspeed[",
    "ifspeed[",
    "net.if.type[",
    "iftype[",
)

LOOPBACK_OR_USELESS_IFACE_PATTERNS = (
    "loopback",
    "null",
    "docker",
    "veth",
    "virbr",
    "br-",
    "tun",
    "tap",
    "vmnet",
    "nvi",
)


def _normalize(value: Any) -> str:
    return str(value or "").strip().lower()


def _iter_names(objects: Iterable[dict[str, Any]] | None) -> Iterable[str]:
    if not objects:
        return []
    names: list[str] = []
    for obj in objects:
        name = obj.get("name")
        if name:
            names.append(_normalize(name))
    return names


def _extract_clean_names(objects: Iterable[dict[str, Any]] | None) -> list[str]:
    names: set[str] = set()
    if not objects:
        return []

    for obj in objects:
        raw_name = str(obj.get("name") or "").strip()
        if raw_name:
            names.add(raw_name)

    return sorted(names, key=lambda value: value.lower())


def is_network_device_role(role: str) -> bool:
    return role in {ROLE_SWITCH, ROLE_ROUTER}


def is_light_monitoring_role(role: str) -> bool:
    return role in {ROLE_SERVER, ROLE_PC}


def _infer_role_from_text(text: str) -> str | None:
    value = _normalize(text)
    if not value:
        return None

    if "switch" in value:
        return ROLE_SWITCH
    if "router" in value:
        return ROLE_ROUTER
    if "server" in value or "linux" in value:
        return ROLE_SERVER
    if (
        "client" in value
        or "pc" in value
        or "computer" in value
        or "workstation" in value
        or "desktop" in value
        or "laptop" in value
    ):
        return ROLE_PC

    return None


def _infer_role_from_tags(tags: Iterable[dict[str, Any]] | None) -> str | None:
    if not tags:
        return None

    for tag in tags:
        tag_name = _normalize(tag.get("tag"))
        tag_value = _normalize(tag.get("value"))
        if tag_name in TAG_ROLE_KEYS:
            role = _infer_role_from_text(tag_value)
            if role:
                return role

    return None


def _infer_role_from_named_objects(objects: Iterable[dict[str, Any]] | None) -> str | None:
    for name in _iter_names(objects):
        role = _infer_role_from_text(name)
        if role:
            return role
    return None


def get_host_group_names(host_payload: dict[str, Any]) -> list[str]:
    return _extract_clean_names(
        host_payload.get("hostgroups") or host_payload.get("groups")
    )


def get_template_names(host_payload: dict[str, Any]) -> list[str]:
    return _extract_clean_names(host_payload.get("parentTemplates"))


def classify_host_role_with_source(host_payload: dict[str, Any]) -> tuple[str, str]:
    role = _infer_role_from_tags(host_payload.get("tags"))
    if role:
        return role, "tags"

    role = _infer_role_from_named_objects(
        host_payload.get("hostgroups") or host_payload.get("groups")
    )
    if role:
        return role, "groups"

    role = _infer_role_from_named_objects(host_payload.get("parentTemplates"))
    if role:
        return role, "templates"

    return ROLE_UNKNOWN, "fallback"


def classify_host_role(host_payload: dict[str, Any]) -> str:
    role, _role_source = classify_host_role_with_source(host_payload)
    return role


def is_walk_or_raw_noise(item_key: str) -> bool:
    key = _normalize(item_key)
    if not key:
        return True

    if ".walk" in key:
        return True
    if key == "snmptrap.fallback":
        return True

    # Linux/storage raw discovery noise
    if key.startswith("vfs.dev."):
        return True
    if key.startswith("vfs.fs.get"):
        return True
    if key.startswith("vfs.fs.dependent[") and key.endswith(",data]"):
        return True
    if key.startswith("vfs.file.contents[/sys/block/"):
        return True

    return False


def _is_disabled_or_unsupported(item: dict[str, Any]) -> bool:
    status = _normalize(item.get("status"))
    state = _normalize(item.get("state"))

    # Zabbix convention:
    # status: 0 enabled / 1 disabled
    # state: 0 normal / 1 not supported
    return status == "1" or state == "1"


def _is_light_storage_key(key: str) -> bool:
    if not key.startswith("vfs.fs."):
        return False
    if "inode" in key:
        return False
    return key.endswith(",pused]") or key.endswith(",used]") or key.endswith(",free]")


def _is_network_policy_key(key: str) -> bool:
    if key in NETWORK_REQUIRED_EXACT_KEYS:
        return True
    if key.startswith(NETWORK_REQUIRED_PREFIXES):
        return True
    if key.startswith(NETWORK_OPTIONAL_PREFIXES):
        return True
    return False


def _is_light_policy_key(key: str) -> bool:
    if key in LIGHT_REQUIRED_EXACT_KEYS:
        return True
    if key.startswith(LIGHT_REQUIRED_PREFIXES):
        return True
    if _is_light_storage_key(key):
        return True
    return False


def _is_unknown_safe_key(key: str) -> bool:
    if key in UNKNOWN_SAFE_EXACT_KEYS:
        return True
    if key.startswith(UNKNOWN_SAFE_PREFIXES):
        return True
    return False


def infer_metric_family(item_key: str) -> str:
    key = _normalize(item_key)
    if not key:
        return "other"

    if key == "icmpping":
        return "ping"
    if key == "icmppingloss":
        return "ping_loss"
    if key == "icmppingsec":
        return "ping_rtt"
    if key == "zabbix[host,snmp,available]":
        return "availability_snmp"
    if key == "zabbix[host,agent,available]":
        return "availability_agent"
    if key == "agent.ping":
        return "agent_ping"

    if key.startswith("net.if.adminstatus[") or key.startswith("ifadminstatus["):
        return "interface_admin_status"
    if key.startswith("net.if.status[") or key.startswith("ifoperstatus["):
        return "interface_oper_status"
    if key.startswith("net.if.in["):
        return "interface_traffic_in"
    if key.startswith("net.if.out["):
        return "interface_traffic_out"
    if key.startswith("net.if.in.errors["):
        return "interface_errors_in"
    if key.startswith("net.if.out.errors["):
        return "interface_errors_out"
    if key.startswith("net.if.in.discards["):
        return "interface_discards_in"
    if key.startswith("net.if.out.discards["):
        return "interface_discards_out"
    if key.startswith("net.if.speed[") or key.startswith("ifhighspeed[") or key.startswith("ifspeed["):
        return "interface_speed"
    if key.startswith("net.if.type[") or key.startswith("iftype["):
        return "interface_type"

    if key.startswith("system.net.uptime["):
        return "system_uptime_network"
    if key.startswith("system.hw.uptime["):
        return "system_uptime_hardware"
    if key == "system.uptime":
        return "system_uptime"

    if key == "system.name":
        return "system_name"
    if key.startswith("system.descr["):
        return "system_description"
    if key.startswith("system.objectid["):
        return "system_objectid"
    if key.startswith("system.location["):
        return "system_location"
    if key.startswith("system.contact["):
        return "system_contact"

    if key.startswith("system.cpu.util"):
        return "cpu_utilization"
    if key == "system.cpu.load[all,avg1]":
        return "cpu_load_avg1"
    if key == "system.cpu.load[all,avg5]":
        return "cpu_load_avg5"

    if key == "vm.memory.size[available]":
        return "memory_available"
    if key == "vm.memory.size[total]":
        return "memory_total"
    if key == "vm.memory.utilization" or key.startswith("vm.memory.util"):
        return "memory_utilization"
    if key.startswith("vm.memory.used"):
        return "memory_used"
    if key.startswith("vm.memory.free"):
        return "memory_free"

    if key.endswith(",pused]") and key.startswith("vfs.fs."):
        return "filesystem_used_percent"
    if key.endswith(",used]") and key.startswith("vfs.fs."):
        return "filesystem_used"
    if key.endswith(",free]") and key.startswith("vfs.fs."):
        return "filesystem_free"

    if key.startswith("sensor.temp"):
        return "sensor_temperature"
    if key.startswith("sensor.fans"):
        return "sensor_fans"
    if key.startswith("sensor.psu"):
        return "sensor_psu"

    return "other"


def should_keep_item(item: dict[str, Any], role: str) -> bool:
    key = _normalize(item.get("key_"))
    if not key:
        return False

    if _is_disabled_or_unsupported(item):
        return False

    if is_walk_or_raw_noise(key):
        return False

    if is_network_device_role(role):
        return _is_network_policy_key(key)

    if is_light_monitoring_role(role):
        return _is_light_policy_key(key)

    return _is_unknown_safe_key(key)


def is_interface_metric_key(item_key: str) -> bool:
    return _is_interface_item_key(item_key)


def _is_interface_item_key(item_key: str) -> bool:
    key = _normalize(item_key)
    return key.startswith(INTERFACE_KEY_PREFIXES)


def _extract_interface_from_name(item_name: str) -> str | None:
    if not item_name:
        return None

    # Example: "... Interface Et0/0(): Bits received"
    match = re.search(r"interface\s+([^\(\]:]+)", item_name, flags=re.IGNORECASE)
    if match:
        return _normalize(match.group(1))
    return None


def _extract_interface_from_key(item_key: str) -> str | None:
    # Example: net.if.in["eth0"] -> eth0
    match = re.search(r'net\.if\.[a-z\._]+\["([^"]+)"', item_key, flags=re.IGNORECASE)
    if match:
        return _normalize(match.group(1))
    return None


def _extract_interface_from_tags(tags: Iterable[dict[str, Any]] | None) -> str | None:
    if not tags:
        return None
    for tag in tags:
        if _normalize(tag.get("tag")) == "interface":
            value = _normalize(tag.get("value"))
            if value:
                return value
    return None


def extract_interface_name(item: dict[str, Any]) -> str | None:
    key = str(item.get("key_") or "")
    name = str(item.get("name") or "")

    from_key = _extract_interface_from_key(key)
    if from_key:
        return from_key

    from_name = _extract_interface_from_name(name)
    if from_name:
        return from_name

    return _extract_interface_from_tags(item.get("tags"))


def _is_useless_interface(interface_name: str) -> bool:
    iface = _normalize(interface_name)
    if not iface:
        return False

    if iface in {"lo", "lo0", "null0"}:
        return True
    if iface.startswith("lo") and iface[2:].isdigit():
        return True

    return any(pattern in iface for pattern in LOOPBACK_OR_USELESS_IFACE_PATTERNS)


def _is_vlan_interface(interface_name: str) -> bool:
    iface = _normalize(interface_name)
    return iface.startswith("vl") or "vlan" in iface


def _interface_signal_type(item_key: str) -> str:
    key = _normalize(item_key)
    if key.startswith("net.if.adminstatus[") or key.startswith("ifadminstatus["):
        return "admin"
    if key.startswith("net.if.status[") or key.startswith("ifoperstatus["):
        return "status"
    if key.startswith("net.if.in[") or key.startswith("net.if.out["):
        return "traffic"
    if (
        key.startswith("net.if.in.errors[")
        or key.startswith("net.if.out.errors[")
        or key.startswith("net.if.in.discards[")
        or key.startswith("net.if.out.discards[")
    ):
        return "quality"
    if key.startswith("net.if.speed[") or key.startswith("ifhighspeed[") or key.startswith("ifspeed["):
        return "speed"
    if key.startswith("net.if.type[") or key.startswith("iftype["):
        return "type"
    return "other"


def select_meaningful_network_interfaces(items: Iterable[dict[str, Any]]) -> set[str]:
    profiles: dict[str, dict[str, bool]] = {}

    for item in items:
        key = _normalize(item.get("key_"))
        if not _is_interface_item_key(key):
            continue

        interface_name = extract_interface_name(item)
        if not interface_name:
            continue

        profile = profiles.setdefault(
            interface_name, {"status": False, "traffic": False, "quality": False}
        )
        signal_type = _interface_signal_type(key)
        if signal_type in profile:
            profile[signal_type] = True

    keep: set[str] = set()
    for interface_name, profile in profiles.items():
        if _is_useless_interface(interface_name):
            continue

        has_meaningful_signal = profile["status"] or profile["traffic"] or profile["quality"]
        if not has_meaningful_signal:
            continue

        # Keep VLAN only if it has status or traffic, otherwise drop it.
        if _is_vlan_interface(interface_name) and not (profile["status"] or profile["traffic"]):
            continue

        keep.add(interface_name)

    return keep


def should_keep_interface_item(
    item: dict[str, Any],
    allowed_interfaces: set[str] | None = None,
) -> bool:
    key = _normalize(item.get("key_"))
    if not _is_interface_item_key(key):
        return True

    interface_name = extract_interface_name(item)
    if not interface_name:
        # If interface cannot be detected, keep it to avoid accidental data loss.
        return True

    if _is_useless_interface(interface_name):
        return False

    if allowed_interfaces is None:
        return True

    return interface_name in allowed_interfaces
