import os
from dataclasses import dataclass
from dotenv import load_dotenv

# Load environment variables from .env file in project root
load_dotenv()


def _get_env(name: str, default: str | None = None, required: bool = False) -> str:
    value = os.getenv(name, default)
    if required and (value is None or str(value).strip() == ""):
        raise ValueError(f"Missing required environment variable: {name}")
    return value if value is not None else ""


def _get_bool_env(name: str, default: str = "false") -> bool:
    value = os.getenv(name, default)
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _get_int_env(name: str, default: str) -> int:
    raw = os.getenv(name, default)
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return int(default)


def _get_float_env(name: str, default: str) -> float:
    raw = os.getenv(name, default)
    try:
        return float(str(raw).strip())
    except (TypeError, ValueError):
        return float(default)


def _get_csv_env(name: str, default: str) -> tuple[str, ...]:
    raw = str(os.getenv(name, default) or "")
    values = [part.strip() for part in raw.split(",") if part.strip()]
    return tuple(values)


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_env: str
    app_debug: bool

    api_host: str
    api_port: int
    ingestion_interval_seconds: int

    zabbix_url: str
    zabbix_user: str
    zabbix_password: str

    ansible_api_url: str
    ansible_timeout_seconds: int
    auto_remediation_enabled: bool
    auto_remediation_include_risk: bool
    auto_remediation_min_confidence: float
    auto_remediation_cooldown_seconds: int
    auto_remediation_max_actions_per_run: int
    auto_remediation_allowed_fault_ids: tuple[str, ...]
    auto_remediation_run_after_ingestion: bool
    auto_remediation_notify_admin_on_persistent: bool
    auto_remediation_escalate_after_seconds: int
    auto_remediation_escalate_after_attempts: int
    admin_alert_webhook_url: str
    admin_alert_timeout_seconds: int

    database_url: str


def load_settings() -> Settings:
    return Settings(
        app_name=_get_env("APP_NAME", "EchoLine AI Engine"),
        app_env=_get_env("APP_ENV", "development"),
        app_debug=_get_bool_env("APP_DEBUG", "true"),

        api_host=_get_env("API_HOST", "127.0.0.1"),
        api_port=int(_get_env("API_PORT", "8002")),
        ingestion_interval_seconds=max(
            10,
            _get_int_env("INGESTION_INTERVAL_SECONDS", "30"),
        ),

        zabbix_url=_get_env("ZABBIX_URL", required=True),
        zabbix_user=_get_env("ZABBIX_USER", required=True),
        zabbix_password=_get_env("ZABBIX_PASSWORD", required=True),

        ansible_api_url=_get_env("ANSIBLE_API_URL", "http://127.0.0.1:5050"),
        ansible_timeout_seconds=_get_int_env("ANSIBLE_TIMEOUT_SECONDS", "25"),
        auto_remediation_enabled=_get_bool_env("AUTO_REMEDIATION_ENABLED", "false"),
        auto_remediation_include_risk=_get_bool_env("AUTO_REMEDIATION_INCLUDE_RISK", "true"),
        auto_remediation_min_confidence=max(
            0.0,
            min(1.0, _get_float_env("AUTO_REMEDIATION_MIN_CONFIDENCE", "0.75")),
        ),
        auto_remediation_cooldown_seconds=max(
            60,
            _get_int_env("AUTO_REMEDIATION_COOLDOWN_SECONDS", "900"),
        ),
        auto_remediation_max_actions_per_run=max(
            1,
            _get_int_env("AUTO_REMEDIATION_MAX_ACTIONS_PER_RUN", "3"),
        ),
        auto_remediation_allowed_fault_ids=_get_csv_env(
            "AUTO_REMEDIATION_ALLOWED_FAULT_IDS",
            "F02_LINK_DOWN",
        ),
        auto_remediation_run_after_ingestion=_get_bool_env(
            "AUTO_REMEDIATION_RUN_AFTER_INGESTION",
            "true",
        ),
        auto_remediation_notify_admin_on_persistent=_get_bool_env(
            "AUTO_REMEDIATION_NOTIFY_ADMIN_ON_PERSISTENT",
            "true",
        ),
        auto_remediation_escalate_after_seconds=max(
            60,
            _get_int_env("AUTO_REMEDIATION_ESCALATE_AFTER_SECONDS", "60"),
        ),
        auto_remediation_escalate_after_attempts=max(
            1,
            _get_int_env("AUTO_REMEDIATION_ESCALATE_AFTER_ATTEMPTS", "1"),
        ),
        admin_alert_webhook_url=_get_env("ADMIN_ALERT_WEBHOOK_URL", ""),
        admin_alert_timeout_seconds=max(
            3,
            _get_int_env("ADMIN_ALERT_TIMEOUT_SECONDS", "8"),
        ),

        database_url=_get_env(
            "DATABASE_URL",
            "postgresql+psycopg2://postgres:1122@localhost:5432/echoline_db",
        ),
    )


settings = load_settings()

ZABBIX_URL = settings.zabbix_url
ZABBIX_USER = settings.zabbix_user
ZABBIX_PASSWORD = settings.zabbix_password
ANSIBLE_API_URL = settings.ansible_api_url
ANSIBLE_TIMEOUT_SECONDS = settings.ansible_timeout_seconds
DATABASE_URL = settings.database_url
