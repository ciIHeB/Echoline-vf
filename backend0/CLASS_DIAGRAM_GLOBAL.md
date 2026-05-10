# EchoLine - Diagramme de Classes Global

```mermaid
classDiagram

%% =========================
%% Application Layer
%% =========================
class FastAPIApp {
  +startup()
  +shutdown()
}

class RoutesAPI {
  +ingestion_run_all()
  +ingestion_status()
  +ingestion_filter_debug()
  +get_zabbix_host_create_options()
  +create_zabbix_host()
  +delete_zabbix_host()
}

class RawDBAPI {
  +list_hosts()
  +get_host()
  +list_host_items()
  +list_host_interfaces()
  +list_host_latest_values()
  +get_host_history()
  +list_problems()
  +alerts_summary()
  +list_topology_links()
  +dashboard_summary()
}

class AITestAPI {
  +ai_test_predict()
  +ai_test_predictions()
}

class IngestionService {
  +run_full_cycle()
  +sync_inventory()
  +sync_metrics()
  +sync_problems()
}

class RawQueryService {
  +list_hosts()
  +get_host_by_id()
  +list_problems()
  +list_topology_links()
  +dashboard_summary()
}

class ZabbixClient {
  +login()
  +get_hosts()
  +get_items()
  +get_active_problems()
  +create_host()
  +delete_host()
}

class AITestModelService {
  +predict()
  +build_final_decision()
}

FastAPIApp --> RoutesAPI
FastAPIApp --> RawDBAPI
FastAPIApp --> AITestAPI

RoutesAPI --> IngestionService
RoutesAPI --> ZabbixClient

RawDBAPI --> RawQueryService

AITestAPI --> RawQueryService
AITestAPI --> AITestModelService

IngestionService --> ZabbixClient

%% =========================
%% Domain / Data Layer
%% =========================
class Host {
  +id: int
  +host: string
  +ip_address: string
  +dns: string
  +port: string
  +role: string
  +monitor_tier: string
  +vendor: string
  +location: string
  +availability: int
  +snmp_available: int
  +agent_available: int
  +last_seen_at: datetime
}

class HostInterface {
  +id: int
  +host_id: int
  +if_index: string
  +name: string
  +type: string
  +admin_status: int
  +oper_status: int
  +enabled_for_monitoring: bool
  +enabled_for_prediction: bool
}

class ZabbixItem {
  +id: int
  +host_id: int
  +interface_id: int
  +zabbix_item_id: string
  +key_: string
  +metric_family: string
  +value_type: int
  +last_sync_clock: int
}

class ItemLatestValue {
  +item_id: int
  +clock: int
  +numeric_value: float
  +raw_value_text: text
  +display_value: text
}

class MetricHistory {
  +id: int
  +item_id: int
  +clock: int
  +numeric_value: float
  +raw_value_text: text
  +display_value: text
  +value_type: int
}

class ZabbixProblem {
  +id: int
  +host_id: int
  +interface_id: int
  +zabbix_event_id: string
  +zabbix_trigger_id: string
  +name: string
  +severity: int
  +status: string
  +acknowledged: bool
  +problem_clock: datetime
  +resolved_clock: datetime
}

class HostGroup {
  +id: int
  +name: string
  +description: string
}

class HostGroupMember {
  +host_id: int
  +group_id: int
}

class Template {
  +id: int
  +name: string
  +category: string
}

class HostTemplate {
  +host_id: int
  +template_id: int
}

class TopologyLink {
  +id: int
  +src_host_id: int
  +src_interface_id: int
  +dst_host_id: int
  +dst_interface_id: int
  +link_type: string
  +discovery_source: string
  +is_active: bool
}

Host "1" --> "0..*" HostInterface : has
Host "1" --> "0..*" ZabbixItem : has
HostInterface "1" --> "0..*" ZabbixItem : measured_by

ZabbixItem "1" --> "0..1" ItemLatestValue : latest
ZabbixItem "1" --> "0..*" MetricHistory : history

Host "1" --> "0..*" ZabbixProblem : has
HostInterface "1" --> "0..*" ZabbixProblem : can_scope

Host "1" --> "0..*" HostGroupMember
HostGroup "1" --> "0..*" HostGroupMember

Host "1" --> "0..*" HostTemplate
Template "1" --> "0..*" HostTemplate

Host "1" --> "0..*" TopologyLink : src
Host "1" --> "0..*" TopologyLink : dst
HostInterface "1" --> "0..*" TopologyLink : src_if
HostInterface "1" --> "0..*" TopologyLink : dst_if

IngestionService --> Host
IngestionService --> HostInterface
IngestionService --> ZabbixItem
IngestionService --> MetricHistory
IngestionService --> ZabbixProblem
IngestionService --> TopologyLink

RawQueryService --> Host
RawQueryService --> HostInterface
RawQueryService --> ZabbixItem
RawQueryService --> ItemLatestValue
RawQueryService --> MetricHistory
RawQueryService --> ZabbixProblem
RawQueryService --> TopologyLink

AITestModelService --> ZabbixProblem
AITestModelService --> ItemLatestValue
```

