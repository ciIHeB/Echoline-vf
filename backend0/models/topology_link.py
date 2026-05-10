from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from storage.database import Base


class TopologyLink(Base):
    __tablename__ = "topology_links"
    __table_args__ = (
        UniqueConstraint("src_interface_id", "dst_interface_id", name="uix_topology_links_src_dst_iface"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    src_host_id: Mapped[int] = mapped_column(
        ForeignKey("hosts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    src_interface_id: Mapped[int] = mapped_column(
        ForeignKey("host_interfaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dst_host_id: Mapped[int] = mapped_column(
        ForeignKey("hosts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dst_interface_id: Mapped[int] = mapped_column(
        ForeignKey("host_interfaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    link_type: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    discovery_source: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    first_seen_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_seen_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)

    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    src_host_ref = relationship("Host", foreign_keys=[src_host_id], backref="outgoing_topology_links")
    dst_host_ref = relationship("Host", foreign_keys=[dst_host_id], backref="incoming_topology_links")
    src_interface_ref = relationship(
        "HostInterface",
        foreign_keys=[src_interface_id],
        backref="outgoing_topology_links",
    )
    dst_interface_ref = relationship(
        "HostInterface",
        foreign_keys=[dst_interface_id],
        backref="incoming_topology_links",
    )
