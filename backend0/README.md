# EchoLine Backend (Raw Data Foundation)

EchoLine backend ingests monitoring data from Zabbix into PostgreSQL with a clean raw-data pipeline.

## Current Scope

This backend is **raw-only**:
- Inventory sync (hosts, groups, templates, interfaces, items)
- Time-series ingestion (metric history + latest values)
- Problem sync (zabbix_problems)
- Manual topology seed sync (topology_links)

AI/recommendation workflows are not part of this runtime.

## Scheduler

On startup, the scheduler runs:
- Ingestion cycle every `INGESTION_INTERVAL_SECONDS` (default: **30s**)
- Auto-remediation execution right after each successful ingestion cycle

## Main Data Flow

1. `sync_inventory()`
- upsert `hosts`
- sync `host_groups` and `host_group_members`
- sync `templates` and `host_templates`
- sync `host_interfaces`
- sync filtered `zabbix_items`

2. `_sync_topology_links()`
- upsert manual links from `storage/topology_seed.json`

3. `poll_metrics()`
- insert into `metric_history`
- upsert into `item_latest_values`

4. `_sync_problems()`
- version-compatible `problem.get` sync into `zabbix_problems`

## API

Swagger:
- `http://127.0.0.1:8002/docs`

Health / ingestion:
- `GET /`
- `POST /ingestion/run`
- `GET /ingestion/status`
- `GET /ingestion/filter-debug`

Raw DB views:
- `GET /db/hosts`
- `GET /db/hosts/{host_id}`
- `GET /db/hosts/{host_id}/items`
- `GET /db/hosts/{host_id}/interfaces`
- `GET /db/hosts/{host_id}/latest-values`
- `GET /db/hosts/{host_id}/history`
- `GET /db/problems`
- `GET /db/topology-links`
- `GET /db/dashboard/summary`

Zabbix host operations:
- `GET /zabbix/hosts/create-options`
- `POST /zabbix/hosts/create`
- `POST /zabbix/hosts/delete`

Ansible maintenance (Linux Ansible API bridge):
- `GET /maintenance/ansible-health`
- `POST /maintenance/repair-interface`
- `GET /maintenance/auto-remediation/settings`
- `GET /maintenance/auto-remediation/plan`
- `POST /maintenance/auto-remediation/run`
- `GET /maintenance/auto-remediation/history`
- `GET /maintenance/auto-remediation/problem-catalog`
- `GET /maintenance/auto-remediation/policies`
- `PUT /maintenance/auto-remediation/policies`
- `DELETE /maintenance/auto-remediation/policies`

AI test (experimental model under `first try in ai model/`):
- `GET /ai-test/status`
- `POST /ai-test/predict`
- `POST /ai-test/predict-from-host/{host_id}`
- `GET /ai-test/predictions`

## Run

```powershell
pip install -r requirements.txt
python -m uvicorn app:app --reload --port 8002
```

## Environment

Required in `.env`:
- `ZABBIX_URL`
- `ZABBIX_USER`
- `ZABBIX_PASSWORD`
- `DATABASE_URL`

Optional Ansible bridge settings:
- `ANSIBLE_API_URL=http://192.168.93.223:5050`
- `ANSIBLE_TIMEOUT_SECONDS=25`

Optional auto-remediation settings:
- `AUTO_REMEDIATION_ENABLED=false`
- `AUTO_REMEDIATION_INCLUDE_RISK=true`
- `AUTO_REMEDIATION_MIN_CONFIDENCE=0.75`
- `AUTO_REMEDIATION_COOLDOWN_SECONDS=60`
- `AUTO_REMEDIATION_MAX_ACTIONS_PER_RUN=3`
- `AUTO_REMEDIATION_ALLOWED_FAULT_IDS=F02_LINK_DOWN`
- `AUTO_REMEDIATION_RUN_AFTER_INGESTION=true`
- `AUTO_REMEDIATION_NOTIFY_ADMIN_ON_PERSISTENT=true`
- `AUTO_REMEDIATION_ESCALATE_AFTER_SECONDS=60`
- `AUTO_REMEDIATION_ESCALATE_AFTER_ATTEMPTS=1`
- `ADMIN_ALERT_WEBHOOK_URL=` (optional; POST webhook for admin escalation)
- `ADMIN_ALERT_TIMEOUT_SECONDS=8`

Optional scheduler setting:
- `INGESTION_INTERVAL_SECONDS=60`

Optional CORS setting:
- `CORS_ALLOW_ORIGINS=http://localhost:3000,http://127.0.0.1:3000`

If `CORS_ALLOW_ORIGINS` is not set, local frontend origins are used by default.
