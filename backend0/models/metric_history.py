from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from storage.database import Base


class MetricHistory(Base):
    """
    Normalized time-series storage for all monitoring data.
    One row per metric per timestamp.
    """

    __tablename__ = "metric_history"

    __table_args__ = (
        UniqueConstraint("item_id", "clock", name="uix_item_clock"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True, index=True)

    item_id: Mapped[int] = mapped_column(
        ForeignKey("zabbix_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Timestamp from Zabbix (Unix clock)
    clock: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)

    # Numeric representation when item can be parsed as numeric (float / uint / enum code).
    numeric_value: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Raw value as returned by Zabbix history.get (string-safe for all history types).
    raw_value_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Human-friendly representation (for enums / textual metrics).
    display_value: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Copied value_type from item snapshot at ingestion time.
    value_type: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    collected_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    item_ref = relationship("ZabbixItem", backref="history")
