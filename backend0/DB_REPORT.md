# EchoLine Backend DB Report

Date: 2026-04-15

This report describes the PostgreSQL structure currently used by the backend, how each table is populated, and how each column is filled.

Note: this report is generated from backend code and schema files, not from a live DB query.

## 1) Ingestion Pipeline (How data flows)
à
Execution order in `IngestionService.run_full_cycle()`:

1. `sync_inventory()`:
   - Upserts `hosts`
   - Syncs `host_groups` + `host_group_members`
   - Syncs `templates` + `host_templates`
   - Syncs `host_interfaces`
   - Syncs `zabbix_items`
2. `_sync_topology_links()`:
   - Seeds `topology_links` from `backend/storage/topology_seed.json`
3. `poll_metrics()`:
   - Inserts `metric_history`
   - Upserts `item_latest_values`
4. `_sync_problems()`:
   - Upserts `zabbix_problems` using `problem.get` (version-compatible)

Main upstream source is Zabbix API via `ZabbixClient`:
- `host.get`
- `item.get`
- `history.get`
- `problem.get`
- `hostgroup.get`
- `template.get`

## 2) Tables and Headers (Columns + fill logic)

### `host_groups`
- `id`: internal PK (auto)
- `name`: from Zabbix host group name (`host.get` groups)
- `description`: currently optional, mostly null
- `created_at`, `updated_at`: auto timestamps

### `host_group_members`
- `host_id`: FK to `hosts.id`
- `group_id`: FK to `host_groups.id`
- `created_at`: auto
- Population: full membership sync per host (create/remove stale links each cycle)

### `hosts`
- `id`: internal PK (auto)
- `host`: technical host name from Zabbix (`host.get -> host`)
- `ip_address`: first interface IP
- `dns`: first interface DNS
- `port`: first interface port
- `role`: classification result (tags -> groups -> templates -> fallback)
- `monitor_tier`: inferred from role:
  - `switch/router -> deep`
  - `server/pc -> light`
  - else `safe-minimal`
- `vendor`: from host tags (tag `vendor`)
- `availability`: computed availability from host + interface signals
- `snmp_available`: from host or SNMP interface availability
- `agent_available`: from agent interface availability
- `last_seen_at`: ingestion timestamp
- `created_at`, `updated_at`: auto

### `templates`
- `id`: internal PK (auto)
- `name`: template name from host payload (`parentTemplates` / `templates`)
- `category`: inferred (`network`, `server`, `pc`) from template name
- `created_at`, `updated_at`: auto

### `host_templates`
- `host_id`: FK
- `template_id`: FK
- `created_at`: auto
- Population: synced each cycle (add current, remove stale)

### `host_interfaces`
- `id`: internal PK (auto)
- `host_id`: FK
- `if_index`: extracted from interface item key where possible
- `name`: normalized interface name (from parsed item key/name)
- `display_name`: description or name
- `type`: from `net.if.type[...]`
- `description`: from item tags or parsed item name
- `speed_bps`: from `net.if.speed[...]` last value
- `admin_status`: from `net.if.adminstatus[...]`
- `oper_status`: from `net.if.status[...]`
- `enabled_for_monitoring`: true for monitored interfaces, false for manual topology-only interfaces
- `enabled_for_prediction`: true for network device roles (`switch/router`)
- `last_seen_at`: ingestion timestamp
- `created_at`, `updated_at`: auto

### `zabbix_items`
- `id`: internal PK (auto)
- `host_id`: FK
- `interface_id`: FK nullable (mapped when item has interface semantics)
- `zabbix_item_id`: Zabbix `itemid`
- `key_`: Zabbix item key
- `name`: item name
- `metric_family`: normalized family inferred from key
- `value_type`: Zabbix value type
- `update_interval_sec`: parsed from item delay
- `enabled_for_monitoring`: true
- `enabled_for_prediction`: role+family rule-based
- `last_sync_clock`: last pulled history clock for that item
- `created_at`, `updated_at`: auto

### `metric_history`
- `id`: internal PK (bigserial)
- `item_id`: FK to `zabbix_items.id`
- `clock`: Unix timestamp from Zabbix history
- `numeric_value`: numeric parsed value when parseable
- `raw_value_text`: raw string value from Zabbix
- `display_value`: display-friendly value (including enum labels where mapped)
- `value_type`: value type snapshot
- `collected_at`: insertion timestamp
- Population: from `history.get` in `poll_metrics()`

### `item_latest_values`
- `item_id`: PK/FK (one row per item)
- `clock`, `numeric_value`, `raw_value_text`, `display_value`, `value_type`
- `collected_at`, `updated_at`
- Population:
  - seeded during inventory from `item.lastclock/lastvalue`
  - continuously upserted from polled history
  - conflict policy keeps the newest `clock`

### `topology_links`
- `id`: internal PK
- `src_host_id`, `src_interface_id`, `dst_host_id`, `dst_interface_id`: resolved from manual seed
- `link_type`: from seed (e.g. `ethernet`, `wan`, `management`)
- `discovery_source`: `manual_seed`
- `is_active`: true if link exists in current seed, false when no longer present
- `first_seen_at`, `last_seen_at`: lifecycle timestamps
- `created_at`, `updated_at`: auto

### `zabbix_problems`
- `id`: internal PK
- `host_id`: FK
- `interface_id`: nullable FK (best-effort extracted from problem text/tags)
- `zabbix_event_id`: unique event ID
- `zabbix_trigger_id`: trigger/object ID
- `name`: problem name
- `severity`: integer severity
- `status`: `PROBLEM` or `RESOLVED`
- `acknowledged`: boolean
- `problem_clock`: time when problem started
- `resolved_clock`: resolution time
- `collected_at`: sync collection time
- `created_at`, `updated_at`: auto
- Population: from `problem.get` with compatibility fallbacks, no unsupported params like `selectHosts`

## 3) Constraints and Indexing (highlights)

Key uniqueness constraints:
- `hosts.host` unique
- `host_group_members (host_id, group_id)` PK
- `host_templates (host_id, template_id)` PK
- `host_interfaces (host_id, if_index)` unique
- `host_interfaces (host_id, name)` unique
- `zabbix_items (host_id, zabbix_item_id)` unique
- `metric_history (item_id, clock)` unique
- `item_latest_values.item_id` PK
- `topology_links (src_interface_id, dst_interface_id)` unique
- `zabbix_problems.zabbix_event_id` unique

Indexing exists for major lookup paths:
- host role/tier/availability
- item host/family/key/sync clock
- history item/clock/collected_at
- latest clock/collected_at
- topology source/destination and active flag
- problems host/status/severity/time

## 4) Data Quality Notes

1. Host identity in DB is now internal:
- `hosts.id` is canonical key
- `hosts.host` is canonical name
- legacy aliases (`zabbix_host_id`, `name`) are transient compatibility properties in model layer only

2. Value reconstruction is now typed:
- history stores numeric + raw text + display text
- latest values are per-item (not global slice reconstruction)

3. Staleness can be computed per item:
- based on latest `clock` vs `update_interval_sec`

4. Stale-host cleanup policy:
- if Zabbix returns hosts, local hosts absent from Zabbix payload are deleted with dependent data
- manual external hosts (`manual:external:*`) are preserved for topology modeling

## 5) Useful API Endpoints for Reporting

- `GET /db/hosts`
- `GET /db/hosts/{host_id}`
- `GET /db/hosts/{host_id}/interfaces`
- `GET /db/hosts/{host_id}/items`
- `GET /db/hosts/{host_id}/latest-values`
- `GET /db/hosts/{host_id}/history`
- `GET /db/problems`
- `GET /db/topology-links`
- `GET /db/dashboard/summary`
- `GET /ingestion/filter-debug`
