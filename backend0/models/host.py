from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from storage.database import Base


class Host(Base):
    __tablename__ = "hosts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    host: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dns: Mapped[str | None] = mapped_column(String(255), nullable=True)
    port: Mapped[str | None] = mapped_column(String(32), nullable=True)

    role: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    monitor_tier: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)

    vendor: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    location: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)

    availability: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    snmp_available: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    agent_available: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    last_seen_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)

    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Backward-compatible transient aliases used by older service code.
    @property
    def role_source(self) -> str | None:
        return None

    @role_source.setter
    def role_source(self, value: str | None) -> None:
        _ = value

    @property
    def host_groups(self) -> str | None:
        return None

    @host_groups.setter
    def host_groups(self, value: str | None) -> None:
        _ = value

    @property
    def template_names(self) -> str | None:
        return None

    @template_names.setter
    def template_names(self, value: str | None) -> None:
        _ = value

    # Keep only internal `id` as identifier in DB.
    # Backward-compatible transient alias for legacy code paths.
    @property
    def zabbix_host_id(self) -> str | None:
        return None

    @zabbix_host_id.setter
    def zabbix_host_id(self, value: str | None) -> None:
        _ = value

    # Keep only `host` as canonical host name in DB.
    # Backward-compatible transient alias.
    @property
    def name(self) -> str:
        return self.host

    @name.setter
    def name(self, value: str | None) -> None:
        normalized = str(value or "").strip()
        if normalized:
            self.host = normalized

    @property
    def model(self) -> str | None:
        return None

    @model.setter
    def model(self, value: str | None) -> None:
        _ = value

    @property
    def os_name(self) -> str | None:
        return None

    @os_name.setter
    def os_name(self, value: str | None) -> None:
        _ = value

    @property
    def serial_number(self) -> str | None:
        return None

    @serial_number.setter
    def serial_number(self, value: str | None) -> None:
        _ = value

    @property
    def contact(self) -> str | None:
        return None

    @contact.setter
    def contact(self, value: str | None) -> None:
        _ = value
