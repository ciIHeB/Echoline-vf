# Auto-Remediation Policy Matrix

This matrix defines which Zabbix problem categories are executed automatically,
semi-automatically, or only with manual validation.

## Modes

- `auto`: execute directly in backend scheduler when eligible
- `semi_auto`: executable via playbook, but requires extra checks/approval gates
- `manual`: never execute blindly
- `auto_always` (host/category override): force recurring automatic attempt for this host+category
- `ignored` (host/category override): skip recurring automatic attempt for this host+category

## Category Matrix

| Category | Mode | Default Playbook | Why |
|---|---|---|---|
| `INTERFACE_LINK_DOWN` | `auto` | `repair-interface-pro.yml` | Safe only for physical interfaces (`Et/Fa/Gi/Te`) with `admin=up` and `oper=down` |
| `HOST_AGENT_UNAVAILABLE` | `semi_auto` | `restart-zabbix-agent.yml` | Restart agent only after reachability checks |
| `HOST_TIME_DESYNC` | `semi_auto` | `fix-time-sync.yml` | NTP sync is usually safe with validation |
| `HOST_LOAD_HIGH` | `manual` | `diagnose-load.yml` | Needs root-cause analysis |
| `HOST_CPU_HIGH` | `manual` | `diagnose-cpu.yml` | Needs workload/process analysis |
| `HOST_DISK_LOW` | `manual` | `diagnose-disk.yml` | Cleanup/deletion risks data loss |
| `INTERFACE_HALF_DUPLEX` | `manual` | `review-duplex.yml` | Duplex/speed changes can impact production |
| `HOST_UNREACHABLE_ICMP` | `manual` | `diagnose-reachability.yml` | Could be WAN/path issue; avoid blind config change |
| `INTERFACE_SPEED_LOWER` | `manual` | `review-speed-negotiation.yml` | Requires peer-side validation |
| `HOST_RECENT_RESTART` | `manual` | `none` | Informational/anomaly event |
| `HOST_PACKAGES_CHANGED` | `manual` | `none` | Change-control event |
| `ZABBIX_ITEMS_MISSING_DATA` | `manual` | `diagnose-monitoring-pipeline.yml` | Monitoring pipeline issue |
| `OTHER` | `manual` | `none` | Unknown pattern |

## Runtime Source

The backend endpoint:

- `GET /maintenance/auto-remediation/problem-catalog?lookback_days=30`

returns a live category summary from `zabbix_problems` using this policy.

## Host + Category Override Rules

Policy rules are backend-persistent (not browser-local):

- `GET /maintenance/auto-remediation/policies`
- `PUT /maintenance/auto-remediation/policies`
- `DELETE /maintenance/auto-remediation/policies`

Rule key = `host|category` (example: `sw-core|INTERFACE_LINK_DOWN`).

This allows:
- per-host `auto_always` when you trust the action for that category
- per-host `ignored` when you want to silence auto for noisy or intentional cases

## Persistent Escalation to Admin

If a problem remains open after auto attempts, backend can escalate to admin webhook:

- `AUTO_REMEDIATION_NOTIFY_ADMIN_ON_PERSISTENT=true`
- `AUTO_REMEDIATION_ESCALATE_AFTER_SECONDS=60`
- `AUTO_REMEDIATION_ESCALATE_AFTER_ATTEMPTS=1`
- `ADMIN_ALERT_WEBHOOK_URL=<your webhook>`

Escalation events are also visible in:

- `GET /maintenance/auto-remediation/history`
