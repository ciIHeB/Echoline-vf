from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from storage.database import Base


class ZabbixItem(Base):
    """
    Catalog of Zabbix items we are monitoring for a host.
    Maps our internal ID to Zabbix's itemid and key.
    """

    __tablename__ = "zabbix_items"
    __table_args__ = (
        UniqueConstraint("host_id", "zabbix_item_id", name="uix_zabbix_items_host_item"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    host_id: Mapped[int] = mapped_column(
        ForeignKey("hosts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    interface_id: Mapped[int | None] = mapped_column(
        ForeignKey("host_interfaces.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Zabbix item identifier (e.g., "45678")
    zabbix_item_id: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )

    # Zabbix key (e.g., "system.cpu.util[,idle]")
    key_: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    # Human-readable name
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Normalized signal family used by downstream querying/feature work.
    metric_family: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    # Zabbix value type (0=float, 3=int, etc.)
    value_type: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    update_interval_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enabled_for_monitoring: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    enabled_for_prediction: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Timestamp of the last point successfully pulled from Zabbix
    last_sync_clock: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    host_ref = relationship("Host", backref="zabbix_items")
    interface_ref = relationship("HostInterface", backref="zabbix_items")
