from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, synonym

from storage.database import Base


class HostInterface(Base):
    __tablename__ = "host_interfaces"

    __table_args__ = (
        UniqueConstraint("host_id", "if_index", name="uix_host_interface_ifindex"),
        UniqueConstraint("host_id", "name", name="uix_host_interface_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    host_id: Mapped[int] = mapped_column(
        ForeignKey("hosts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    if_index: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    speed_bps: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    admin_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    oper_status: Mapped[int | None] = mapped_column(Integer, nullable=True)

    enabled_for_monitoring: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    enabled_for_prediction: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_seen_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)

    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    host_ref = relationship("Host", backref="host_interfaces")

    # Backward-compatible aliases for existing ingestion/query code.
    interface_name = synonym("name")
    interface_index = synonym("if_index")
    interface_type = synonym("type")
    speed = synonym("speed_bps")
