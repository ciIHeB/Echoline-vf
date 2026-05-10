from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from storage.database import Base


class ItemLatestValue(Base):
    """
    Snapshot table: exactly one latest value row per monitored item.
    """

    __tablename__ = "item_latest_values"

    item_id: Mapped[int] = mapped_column(
        ForeignKey("zabbix_items.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
        index=True,
    )
    clock: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    numeric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    value_type: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    collected_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    item_ref = relationship("ZabbixItem", backref="latest_value")
