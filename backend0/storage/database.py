from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker


from config import DATABASE_URL


engine = create_engine(
    DATABASE_URL,
    future=True,
    pool_pre_ping=True,
    echo=False,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    future=True,
)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def db_session():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db() -> None:
    import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _ensure_final_schema()


def _run_statements(statements: list[str]) -> None:
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))


def _ensure_final_schema() -> None:
    _run_statements(
        [
            # ----------------------------
            # hosts
            # ----------------------------
            "ALTER TABLE hosts ADD COLUMN IF NOT EXISTS vendor VARCHAR(128)",
            "ALTER TABLE hosts ADD COLUMN IF NOT EXISTS availability INTEGER",
            "ALTER TABLE hosts ADD COLUMN IF NOT EXISTS snmp_available INTEGER",
            "ALTER TABLE hosts ADD COLUMN IF NOT EXISTS agent_available INTEGER",
            "ALTER TABLE hosts ADD COLUMN IF NOT EXISTS location VARCHAR(128)",
            "ALTER TABLE hosts ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMPTZ",
            "DROP INDEX IF EXISTS idx_hosts_status",
            "ALTER TABLE hosts DROP COLUMN IF EXISTS status",
            "ALTER TABLE hosts DROP COLUMN IF EXISTS zabbix_host_id",
            "ALTER TABLE hosts DROP COLUMN IF EXISTS name",
            "ALTER TABLE hosts DROP COLUMN IF EXISTS model",
            "ALTER TABLE hosts DROP COLUMN IF EXISTS os_name",
            "ALTER TABLE hosts DROP COLUMN IF EXISTS serial_number",
            "ALTER TABLE hosts DROP COLUMN IF EXISTS contact",
            "ALTER TABLE hosts DROP COLUMN IF EXISTS role_source",
            "ALTER TABLE hosts DROP COLUMN IF EXISTS host_groups",
            "ALTER TABLE hosts DROP COLUMN IF EXISTS template_names",
            "CREATE INDEX IF NOT EXISTS idx_hosts_host ON hosts(host)",
            "CREATE INDEX IF NOT EXISTS idx_hosts_role ON hosts(role)",
            "CREATE INDEX IF NOT EXISTS idx_hosts_monitor_tier ON hosts(monitor_tier)",
            "CREATE INDEX IF NOT EXISTS idx_hosts_availability ON hosts(availability)",
            "CREATE INDEX IF NOT EXISTS idx_hosts_vendor ON hosts(vendor)",
            "CREATE INDEX IF NOT EXISTS idx_hosts_location ON hosts(location)",
            "CREATE INDEX IF NOT EXISTS idx_hosts_last_seen_at ON hosts(last_seen_at)",
            # ----------------------------
            # host_groups / templates
            # ----------------------------
            """
            CREATE TABLE IF NOT EXISTS host_groups (
                id SERIAL PRIMARY KEY,
                name VARCHAR(255) NOT NULL UNIQUE,
                description VARCHAR(512),
                created_at TIMESTAMPTZ DEFAULT NOW(),
                updated_at TIMESTAMPTZ DEFAULT NOW()
            )
            """,
            "ALTER TABLE host_groups DROP COLUMN IF EXISTS zabbix_group_id",
            "CREATE INDEX IF NOT EXISTS idx_host_groups_name ON host_groups(name)",
            """
            CREATE TABLE IF NOT EXISTS templates (
                id SERIAL PRIMARY KEY,
                name VARCHAR(255) NOT NULL UNIQUE,
                category VARCHAR(64),
                created_at TIMESTAMPTZ DEFAULT NOW(),
                updated_at TIMESTAMPTZ DEFAULT NOW()
            )
            """,
            "ALTER TABLE templates DROP COLUMN IF EXISTS zabbix_template_id",
            "CREATE INDEX IF NOT EXISTS idx_templates_name ON templates(name)",
            "CREATE INDEX IF NOT EXISTS idx_templates_category ON templates(category)",
            # ----------------------------
            # host_interfaces
            # ----------------------------
            """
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
                updated_at TIMESTAMPTZ DEFAULT NOW()
            )
            """,
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema='public' AND table_name='host_interfaces' AND column_name='interface_index'
                ) AND NOT EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema='public' AND table_name='host_interfaces' AND column_name='if_index'
                ) THEN
                    ALTER TABLE host_interfaces RENAME COLUMN interface_index TO if_index;
                END IF;

                IF EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema='public' AND table_name='host_interfaces' AND column_name='interface_name'
                ) AND NOT EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema='public' AND table_name='host_interfaces' AND column_name='name'
                ) THEN
                    ALTER TABLE host_interfaces RENAME COLUMN interface_name TO name;
                END IF;

                IF EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema='public' AND table_name='host_interfaces' AND column_name='interface_type'
                ) AND NOT EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema='public' AND table_name='host_interfaces' AND column_name='type'
                ) THEN
                    ALTER TABLE host_interfaces RENAME COLUMN interface_type TO type;
                END IF;

                IF EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema='public' AND table_name='host_interfaces' AND column_name='speed'
                ) AND NOT EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema='public' AND table_name='host_interfaces' AND column_name='speed_bps'
                ) THEN
                    ALTER TABLE host_interfaces RENAME COLUMN speed TO speed_bps;
                END IF;
            END
            $$;
            """,
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS if_index VARCHAR(64)",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS name VARCHAR(128)",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS display_name VARCHAR(255)",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS type VARCHAR(64)",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS description VARCHAR(255)",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS speed_bps BIGINT",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS admin_status INTEGER",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS oper_status INTEGER",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS enabled_for_monitoring BOOLEAN NOT NULL DEFAULT TRUE",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS enabled_for_prediction BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMPTZ",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW()",
            "ALTER TABLE host_interfaces ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW()",
            "UPDATE host_interfaces SET display_name = name WHERE display_name IS NULL AND name IS NOT NULL",
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'host_interfaces'
                      AND column_name = 'speed_bps'
                      AND data_type = 'integer'
                ) THEN
                    ALTER TABLE host_interfaces
                    ALTER COLUMN speed_bps TYPE BIGINT
                    USING speed_bps::BIGINT;
                END IF;
            END
            $$;
            """,
            # ----------------------------
            # zabbix_items
            # ----------------------------
            "ALTER TABLE zabbix_items ADD COLUMN IF NOT EXISTS interface_id INTEGER",
            "ALTER TABLE zabbix_items ADD COLUMN IF NOT EXISTS metric_family VARCHAR(64)",
            "ALTER TABLE zabbix_items ADD COLUMN IF NOT EXISTS update_interval_sec INTEGER",
            "ALTER TABLE zabbix_items ADD COLUMN IF NOT EXISTS enabled_for_monitoring BOOLEAN NOT NULL DEFAULT TRUE",
            "ALTER TABLE zabbix_items ADD COLUMN IF NOT EXISTS enabled_for_prediction BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE zabbix_items ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW()",
            "ALTER TABLE zabbix_items ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW()",
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conname = 'fk_zabbix_items_interface_id'
                ) THEN
                    ALTER TABLE zabbix_items
                    ADD CONSTRAINT fk_zabbix_items_interface_id
                    FOREIGN KEY (interface_id) REFERENCES host_interfaces(id) ON DELETE SET NULL;
                END IF;
            END
            $$;
            """,
            # ----------------------------
            # metric_history
            # ----------------------------
            "ALTER TABLE metric_history ADD COLUMN IF NOT EXISTS numeric_value DOUBLE PRECISION",
            "ALTER TABLE metric_history ADD COLUMN IF NOT EXISTS raw_value_text TEXT",
            "ALTER TABLE metric_history ADD COLUMN IF NOT EXISTS display_value TEXT",
            "ALTER TABLE metric_history ADD COLUMN IF NOT EXISTS value_type INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE metric_history ADD COLUMN IF NOT EXISTS collected_at TIMESTAMPTZ DEFAULT NOW()",
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema='public' AND table_name='metric_history' AND column_name='value'
                ) THEN
                    UPDATE metric_history
                    SET numeric_value = value
                    WHERE numeric_value IS NULL AND value IS NOT NULL;

                    -- Legacy schema safety: avoid NOT NULL crashes during new inserts
                    -- while migrating from old float-only column.
                    ALTER TABLE metric_history
                    ALTER COLUMN value DROP NOT NULL;
                END IF;
            END
            $$;
            """,
            "ALTER TABLE metric_history DROP COLUMN IF EXISTS value",
            """
            CREATE TABLE IF NOT EXISTS item_latest_values (
                item_id INTEGER PRIMARY KEY REFERENCES zabbix_items(id) ON DELETE CASCADE,
                clock BIGINT NOT NULL,
                numeric_value DOUBLE PRECISION,
                raw_value_text TEXT,
                display_value TEXT,
                value_type INTEGER NOT NULL DEFAULT 0,
                collected_at TIMESTAMPTZ DEFAULT NOW(),
                updated_at TIMESTAMPTZ DEFAULT NOW()
            )
            """,
            # ----------------------------
            # zabbix_problems
            # ----------------------------
            "ALTER TABLE zabbix_problems ADD COLUMN IF NOT EXISTS interface_id INTEGER",
            "ALTER TABLE zabbix_problems ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW()",
            "ALTER TABLE zabbix_problems ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW()",
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conname = 'fk_zabbix_problems_interface_id'
                ) THEN
                    ALTER TABLE zabbix_problems
                    ADD CONSTRAINT fk_zabbix_problems_interface_id
                    FOREIGN KEY (interface_id) REFERENCES host_interfaces(id) ON DELETE SET NULL;
                END IF;
            END
            $$;
            """,
            # ----------------------------
            # topology_links / mappings
            # ----------------------------
            """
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
                updated_at TIMESTAMPTZ DEFAULT NOW()
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS host_group_members (
                host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
                group_id INTEGER NOT NULL REFERENCES host_groups(id) ON DELETE CASCADE,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                PRIMARY KEY (host_id, group_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS host_templates (
                host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
                template_id INTEGER NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                PRIMARY KEY (host_id, template_id)
            )
            """,
            # ----------------------------
            # dedup + unique constraints
            # ----------------------------
            """
            DROP TABLE IF EXISTS tmp_host_interfaces_ifindex_dedup
            """,
            """
            CREATE TEMP TABLE tmp_host_interfaces_ifindex_dedup AS
            WITH ranked AS (
                SELECT
                    id,
                    host_id,
                    if_index,
                    FIRST_VALUE(id) OVER (
                        PARTITION BY host_id, if_index
                        ORDER BY
                            (oper_status = 1) DESC,
                            COALESCE(last_seen_at, updated_at, created_at) DESC,
                            id DESC
                    ) AS keep_id,
                    ROW_NUMBER() OVER (
                        PARTITION BY host_id, if_index
                        ORDER BY
                            (oper_status = 1) DESC,
                            COALESCE(last_seen_at, updated_at, created_at) DESC,
                            id DESC
                    ) AS rn
                FROM host_interfaces
                WHERE if_index IS NOT NULL AND if_index <> ''
            )
            SELECT id AS lose_id, keep_id
            FROM ranked
            WHERE rn > 1
            """,
            """
            UPDATE zabbix_items AS items
            SET interface_id = dedup.keep_id
            FROM tmp_host_interfaces_ifindex_dedup AS dedup
            WHERE items.interface_id = dedup.lose_id
            """,
            """
            UPDATE zabbix_problems AS problems
            SET interface_id = dedup.keep_id
            FROM tmp_host_interfaces_ifindex_dedup AS dedup
            WHERE problems.interface_id = dedup.lose_id
            """,
            """
            UPDATE topology_links AS links
            SET src_interface_id = dedup.keep_id
            FROM tmp_host_interfaces_ifindex_dedup AS dedup
            WHERE links.src_interface_id = dedup.lose_id
            """,
            """
            UPDATE topology_links AS links
            SET dst_interface_id = dedup.keep_id
            FROM tmp_host_interfaces_ifindex_dedup AS dedup
            WHERE links.dst_interface_id = dedup.lose_id
            """,
            """
            DELETE FROM host_interfaces AS interfaces
            USING tmp_host_interfaces_ifindex_dedup AS dedup
            WHERE interfaces.id = dedup.lose_id
            """,
            """
            DROP TABLE IF EXISTS tmp_zabbix_item_dedup_map
            """,
            """
            CREATE TEMP TABLE tmp_zabbix_item_dedup_map AS
            WITH ranked AS (
                SELECT
                    id,
                    host_id,
                    zabbix_item_id,
                    FIRST_VALUE(id) OVER (
                        PARTITION BY host_id, zabbix_item_id
                        ORDER BY
                            (interface_id IS NOT NULL) DESC,
                            (metric_family IS NOT NULL AND metric_family <> '') DESC,
                            last_sync_clock DESC,
                            id DESC
                    ) AS keep_id,
                    ROW_NUMBER() OVER (
                        PARTITION BY host_id, zabbix_item_id
                        ORDER BY
                            (interface_id IS NOT NULL) DESC,
                            (metric_family IS NOT NULL AND metric_family <> '') DESC,
                            last_sync_clock DESC,
                            id DESC
                    ) AS rn
                FROM zabbix_items
            )
            SELECT id AS lose_id, keep_id
            FROM ranked
            WHERE rn > 1
            """,
            """
            UPDATE metric_history AS history
            SET item_id = dedup.keep_id
            FROM tmp_zabbix_item_dedup_map AS dedup
            WHERE history.item_id = dedup.lose_id
              AND NOT EXISTS (
                  SELECT 1
                  FROM metric_history AS existing
                  WHERE existing.item_id = dedup.keep_id
                    AND existing.clock = history.clock
              )
            """,
            """
            INSERT INTO item_latest_values (
                item_id, clock, numeric_value, raw_value_text, display_value, value_type, collected_at, updated_at
            )
            SELECT
                dedup.keep_id,
                latest.clock,
                latest.numeric_value,
                latest.raw_value_text,
                latest.display_value,
                latest.value_type,
                latest.collected_at,
                NOW()
            FROM item_latest_values AS latest
            JOIN tmp_zabbix_item_dedup_map AS dedup
              ON latest.item_id = dedup.lose_id
            ON CONFLICT (item_id) DO UPDATE
            SET
                clock = EXCLUDED.clock,
                numeric_value = EXCLUDED.numeric_value,
                raw_value_text = EXCLUDED.raw_value_text,
                display_value = EXCLUDED.display_value,
                value_type = EXCLUDED.value_type,
                collected_at = EXCLUDED.collected_at,
                updated_at = NOW()
            WHERE EXCLUDED.clock >= item_latest_values.clock
            """,
            """
            DELETE FROM item_latest_values AS latest
            USING tmp_zabbix_item_dedup_map AS dedup
            WHERE latest.item_id = dedup.lose_id
            """,
            """
            DELETE FROM metric_history AS history
            USING tmp_zabbix_item_dedup_map AS dedup
            WHERE history.item_id = dedup.lose_id
            """,
            """
            DELETE FROM zabbix_items AS items
            USING tmp_zabbix_item_dedup_map AS dedup
            WHERE items.id = dedup.lose_id
            """,
            """
            WITH ranked AS (
                SELECT
                    id,
                    ROW_NUMBER() OVER (
                        PARTITION BY item_id, clock
                        ORDER BY id DESC
                    ) AS rn
                FROM metric_history
            )
            DELETE FROM metric_history AS history
            USING ranked
            WHERE history.id = ranked.id
              AND ranked.rn > 1
            """,
            """
            WITH ranked AS (
                SELECT
                    id,
                    ROW_NUMBER() OVER (
                        PARTITION BY zabbix_event_id
                        ORDER BY COALESCE(collected_at, updated_at, created_at) DESC, id DESC
                    ) AS rn
                FROM zabbix_problems
                WHERE zabbix_event_id IS NOT NULL AND zabbix_event_id <> ''
            )
            DELETE FROM zabbix_problems AS problems
            USING ranked
            WHERE problems.id = ranked.id
              AND ranked.rn > 1
            """,
            """
            WITH ranked AS (
                SELECT
                    id,
                    ROW_NUMBER() OVER (
                        PARTITION BY src_interface_id, dst_interface_id
                        ORDER BY is_active DESC, COALESCE(last_seen_at, updated_at, created_at) DESC, id DESC
                    ) AS rn
                FROM topology_links
            )
            DELETE FROM topology_links AS links
            USING ranked
            WHERE links.id = ranked.id
              AND ranked.rn > 1
            """,
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conname = 'uix_host_interface_name'
                ) THEN
                    ALTER TABLE host_interfaces
                    ADD CONSTRAINT uix_host_interface_name
                    UNIQUE (host_id, name);
                END IF;
            END
            $$;
            """,
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conname = 'uix_host_interface_ifindex'
                ) THEN
                    ALTER TABLE host_interfaces
                    ADD CONSTRAINT uix_host_interface_ifindex
                    UNIQUE (host_id, if_index);
                END IF;
            END
            $$;
            """,
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conname = 'uix_zabbix_items_host_item'
                ) THEN
                    ALTER TABLE zabbix_items
                    ADD CONSTRAINT uix_zabbix_items_host_item
                    UNIQUE (host_id, zabbix_item_id);
                END IF;
            END
            $$;
            """,
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conname = 'uix_item_clock'
                ) THEN
                    ALTER TABLE metric_history
                    ADD CONSTRAINT uix_item_clock
                    UNIQUE (item_id, clock);
                END IF;
            END
            $$;
            """,
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conname = 'uix_topology_links_src_dst_iface'
                ) THEN
                    ALTER TABLE topology_links
                    ADD CONSTRAINT uix_topology_links_src_dst_iface
                    UNIQUE (src_interface_id, dst_interface_id);
                END IF;
            END
            $$;
            """,
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conname = 'uix_zabbix_problems_event_id'
                ) THEN
                    ALTER TABLE zabbix_problems
                    ADD CONSTRAINT uix_zabbix_problems_event_id
                    UNIQUE (zabbix_event_id);
                END IF;
            END
            $$;
            """,
            # ----------------------------
            # final indexes
            # ----------------------------
            "CREATE INDEX IF NOT EXISTS idx_host_group_members_group_id ON host_group_members(group_id)",
            "CREATE INDEX IF NOT EXISTS idx_host_templates_template_id ON host_templates(template_id)",
            "CREATE INDEX IF NOT EXISTS idx_host_interfaces_host_id ON host_interfaces(host_id)",
            "CREATE INDEX IF NOT EXISTS idx_host_interfaces_if_index ON host_interfaces(if_index)",
            "CREATE INDEX IF NOT EXISTS idx_host_interfaces_name ON host_interfaces(name)",
            "CREATE INDEX IF NOT EXISTS idx_host_interfaces_monitoring ON host_interfaces(enabled_for_monitoring)",
            "CREATE INDEX IF NOT EXISTS idx_host_interfaces_prediction ON host_interfaces(enabled_for_prediction)",
            "CREATE INDEX IF NOT EXISTS idx_host_interfaces_last_seen_at ON host_interfaces(last_seen_at)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_items_host_id ON zabbix_items(host_id)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_items_interface_id ON zabbix_items(interface_id)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_items_key ON zabbix_items(key_)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_items_metric_family ON zabbix_items(metric_family)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_items_update_interval_sec ON zabbix_items(update_interval_sec)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_items_monitoring ON zabbix_items(enabled_for_monitoring)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_items_prediction ON zabbix_items(enabled_for_prediction)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_items_last_sync_clock ON zabbix_items(last_sync_clock)",
            "CREATE INDEX IF NOT EXISTS idx_metric_history_item_id ON metric_history(item_id)",
            "CREATE INDEX IF NOT EXISTS idx_metric_history_clock ON metric_history(clock)",
            "CREATE INDEX IF NOT EXISTS idx_metric_history_value_type ON metric_history(value_type)",
            "CREATE INDEX IF NOT EXISTS idx_metric_history_collected_at ON metric_history(collected_at)",
            "CREATE INDEX IF NOT EXISTS idx_item_latest_values_clock ON item_latest_values(clock)",
            "CREATE INDEX IF NOT EXISTS idx_item_latest_values_value_type ON item_latest_values(value_type)",
            "CREATE INDEX IF NOT EXISTS idx_item_latest_values_collected_at ON item_latest_values(collected_at)",
            "CREATE INDEX IF NOT EXISTS idx_topology_links_src_host_id ON topology_links(src_host_id)",
            "CREATE INDEX IF NOT EXISTS idx_topology_links_dst_host_id ON topology_links(dst_host_id)",
            "CREATE INDEX IF NOT EXISTS idx_topology_links_src_interface_id ON topology_links(src_interface_id)",
            "CREATE INDEX IF NOT EXISTS idx_topology_links_dst_interface_id ON topology_links(dst_interface_id)",
            "CREATE INDEX IF NOT EXISTS idx_topology_links_is_active ON topology_links(is_active)",
            "CREATE INDEX IF NOT EXISTS idx_topology_links_last_seen_at ON topology_links(last_seen_at)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_problems_host_id ON zabbix_problems(host_id)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_problems_interface_id ON zabbix_problems(interface_id)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_problems_status ON zabbix_problems(status)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_problems_severity ON zabbix_problems(severity)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_problems_problem_clock ON zabbix_problems(problem_clock)",
            "CREATE INDEX IF NOT EXISTS idx_zabbix_problems_collected_at ON zabbix_problems(collected_at)",
        ]
    )
