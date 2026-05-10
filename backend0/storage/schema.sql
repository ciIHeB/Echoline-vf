CREATE TABLE IF NOT EXISTS host_groups (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    description VARCHAR(512),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS hosts (
    id SERIAL PRIMARY KEY,
    host VARCHAR(255) NOT NULL UNIQUE,
    ip_address VARCHAR(64),
    dns VARCHAR(255),
    port VARCHAR(32),
    role VARCHAR(32),
    monitor_tier VARCHAR(32),
    vendor VARCHAR(128),
    location VARCHAR(128),
    availability INTEGER,
    snmp_available INTEGER,
    agent_available INTEGER,
    last_seen_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS host_group_members (
    host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
    group_id INTEGER NOT NULL REFERENCES host_groups(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (host_id, group_id)
);

CREATE TABLE IF NOT EXISTS host_interfaces (
    id SERIAL PRIMARY KEY,
    host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
    if_index VARCHAR(64),
    name VARCHAR(128) NOT NULL,
    display_name VARCHAR(255),
    type VARCHAR(64),
    description VARCHAR(255),
    speed_bps BIGINT,
    admin_status INTEGER,
    oper_status INTEGER,
    enabled_for_monitoring BOOLEAN NOT NULL DEFAULT TRUE,
    enabled_for_prediction BOOLEAN NOT NULL DEFAULT FALSE,
    last_seen_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT uix_host_interface_ifindex UNIQUE (host_id, if_index),
    CONSTRAINT uix_host_interface_name UNIQUE (host_id, name)
);

CREATE TABLE IF NOT EXISTS templates (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    category VARCHAR(64),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS host_templates (
    host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
    template_id INTEGER NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (host_id, template_id)
);

CREATE TABLE IF NOT EXISTS zabbix_items (
    id SERIAL PRIMARY KEY,
    host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
    interface_id INTEGER REFERENCES host_interfaces(id) ON DELETE SET NULL,
    zabbix_item_id VARCHAR(64) NOT NULL,
    key_ VARCHAR(255) NOT NULL,
    name VARCHAR(255),
    metric_family VARCHAR(64),
    value_type INTEGER NOT NULL DEFAULT 0,
    update_interval_sec INTEGER,
    enabled_for_monitoring BOOLEAN NOT NULL DEFAULT TRUE,
    enabled_for_prediction BOOLEAN NOT NULL DEFAULT FALSE,
    last_sync_clock BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT uix_zabbix_items_host_item UNIQUE (host_id, zabbix_item_id)
);

CREATE TABLE IF NOT EXISTS metric_history (
    id BIGSERIAL PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES zabbix_items(id) ON DELETE CASCADE,
    clock BIGINT NOT NULL,
    numeric_value DOUBLE PRECISION,
    raw_value_text TEXT,
    display_value TEXT,
    value_type INTEGER NOT NULL DEFAULT 0,
    collected_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT uix_item_clock UNIQUE (item_id, clock)
);

CREATE TABLE IF NOT EXISTS item_latest_values (
    item_id INTEGER PRIMARY KEY REFERENCES zabbix_items(id) ON DELETE CASCADE,
    clock BIGINT NOT NULL,
    numeric_value DOUBLE PRECISION,
    raw_value_text TEXT,
    display_value TEXT,
    value_type INTEGER NOT NULL DEFAULT 0,
    collected_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS topology_links (
    id SERIAL PRIMARY KEY,
    src_host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
    src_interface_id INTEGER NOT NULL REFERENCES host_interfaces(id) ON DELETE CASCADE,
    dst_host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
    dst_interface_id INTEGER NOT NULL REFERENCES host_interfaces(id) ON DELETE CASCADE,
    link_type VARCHAR(32),
    discovery_source VARCHAR(64),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    first_seen_at TIMESTAMPTZ,
    last_seen_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT uix_topology_links_src_dst_iface UNIQUE (src_interface_id, dst_interface_id)
);

CREATE TABLE IF NOT EXISTS zabbix_problems (
    id SERIAL PRIMARY KEY,
    host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
    interface_id INTEGER REFERENCES host_interfaces(id) ON DELETE SET NULL,
    zabbix_event_id VARCHAR(64) NOT NULL UNIQUE,
    zabbix_trigger_id VARCHAR(64),
    name VARCHAR(512) NOT NULL,
    severity INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL DEFAULT 'PROBLEM',
    acknowledged BOOLEAN NOT NULL DEFAULT FALSE,
    problem_clock TIMESTAMPTZ,
    resolved_clock TIMESTAMPTZ,
    collected_at TIMESTAMPTZ DEFAULT NOW(),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_host_groups_name ON host_groups(name);

CREATE INDEX IF NOT EXISTS idx_hosts_host ON hosts(host);
CREATE INDEX IF NOT EXISTS idx_hosts_role ON hosts(role);
CREATE INDEX IF NOT EXISTS idx_hosts_monitor_tier ON hosts(monitor_tier);
CREATE INDEX IF NOT EXISTS idx_hosts_availability ON hosts(availability);
CREATE INDEX IF NOT EXISTS idx_hosts_vendor ON hosts(vendor);
CREATE INDEX IF NOT EXISTS idx_hosts_location ON hosts(location);
CREATE INDEX IF NOT EXISTS idx_hosts_last_seen_at ON hosts(last_seen_at);

CREATE INDEX IF NOT EXISTS idx_host_group_members_group_id ON host_group_members(group_id);

CREATE INDEX IF NOT EXISTS idx_host_interfaces_host_id ON host_interfaces(host_id);
CREATE INDEX IF NOT EXISTS idx_host_interfaces_if_index ON host_interfaces(if_index);
CREATE INDEX IF NOT EXISTS idx_host_interfaces_name ON host_interfaces(name);
CREATE INDEX IF NOT EXISTS idx_host_interfaces_monitoring ON host_interfaces(enabled_for_monitoring);
CREATE INDEX IF NOT EXISTS idx_host_interfaces_prediction ON host_interfaces(enabled_for_prediction);
CREATE INDEX IF NOT EXISTS idx_host_interfaces_last_seen_at ON host_interfaces(last_seen_at);

CREATE INDEX IF NOT EXISTS idx_templates_name ON templates(name);
CREATE INDEX IF NOT EXISTS idx_templates_category ON templates(category);

CREATE INDEX IF NOT EXISTS idx_host_templates_template_id ON host_templates(template_id);

CREATE INDEX IF NOT EXISTS idx_zabbix_items_host_id ON zabbix_items(host_id);
CREATE INDEX IF NOT EXISTS idx_zabbix_items_interface_id ON zabbix_items(interface_id);
CREATE INDEX IF NOT EXISTS idx_zabbix_items_key ON zabbix_items(key_);
CREATE INDEX IF NOT EXISTS idx_zabbix_items_metric_family ON zabbix_items(metric_family);
CREATE INDEX IF NOT EXISTS idx_zabbix_items_update_interval_sec ON zabbix_items(update_interval_sec);
CREATE INDEX IF NOT EXISTS idx_zabbix_items_monitoring ON zabbix_items(enabled_for_monitoring);
CREATE INDEX IF NOT EXISTS idx_zabbix_items_prediction ON zabbix_items(enabled_for_prediction);
CREATE INDEX IF NOT EXISTS idx_zabbix_items_last_sync_clock ON zabbix_items(last_sync_clock);

CREATE INDEX IF NOT EXISTS idx_metric_history_item_id ON metric_history(item_id);
CREATE INDEX IF NOT EXISTS idx_metric_history_clock ON metric_history(clock);
CREATE INDEX IF NOT EXISTS idx_metric_history_value_type ON metric_history(value_type);
CREATE INDEX IF NOT EXISTS idx_metric_history_collected_at ON metric_history(collected_at);

CREATE INDEX IF NOT EXISTS idx_item_latest_values_clock ON item_latest_values(clock);
CREATE INDEX IF NOT EXISTS idx_item_latest_values_value_type ON item_latest_values(value_type);
CREATE INDEX IF NOT EXISTS idx_item_latest_values_collected_at ON item_latest_values(collected_at);

CREATE INDEX IF NOT EXISTS idx_topology_links_src_host_id ON topology_links(src_host_id);
CREATE INDEX IF NOT EXISTS idx_topology_links_dst_host_id ON topology_links(dst_host_id);
CREATE INDEX IF NOT EXISTS idx_topology_links_src_interface_id ON topology_links(src_interface_id);
CREATE INDEX IF NOT EXISTS idx_topology_links_dst_interface_id ON topology_links(dst_interface_id);
CREATE INDEX IF NOT EXISTS idx_topology_links_is_active ON topology_links(is_active);
CREATE INDEX IF NOT EXISTS idx_topology_links_last_seen_at ON topology_links(last_seen_at);

CREATE INDEX IF NOT EXISTS idx_zabbix_problems_host_id ON zabbix_problems(host_id);
CREATE INDEX IF NOT EXISTS idx_zabbix_problems_interface_id ON zabbix_problems(interface_id);
CREATE INDEX IF NOT EXISTS idx_zabbix_problems_status ON zabbix_problems(status);
CREATE INDEX IF NOT EXISTS idx_zabbix_problems_severity ON zabbix_problems(severity);
CREATE INDEX IF NOT EXISTS idx_zabbix_problems_problem_clock ON zabbix_problems(problem_clock);
CREATE INDEX IF NOT EXISTS idx_zabbix_problems_collected_at ON zabbix_problems(collected_at);
