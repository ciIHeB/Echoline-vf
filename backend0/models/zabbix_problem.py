from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from storage.database import Base


class ZabbixProblem(Base):
    """
    Active problems fetched from Zabbix via problem.get / trigger.get.

    These are RAW Zabbix problems, separate from AI-generated Incidents.
    They can be used to:
      - Feed into the anomaly/risk engines as hard signals
      - Cross-reference with AI incidents on the dashboard
      - Track resolution time vs. AI prediction accuracy
    """

    __tablename__ = "zabbix_problems"
    __table_args__ = (
        UniqueConstraint("zabbix_event_id", name="uix_zabbix_problems_event_id"),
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

    # Zabbix identifiers
    zabbix_event_id: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )
    zabbix_trigger_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Problem details
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    severity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # severity: 0=Not classified, 1=Info, 2=Warning, 3=Average, 4=High, 5=Disaster

    # State
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PROBLEM", index=True
    )
    # status: PROBLEM | RESOLVED

    acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Timestamps (from Zabbix)
    problem_clock: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    resolved_clock: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # When we collected this record
    collected_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    host_ref = relationship("Host", backref="zabbix_problems")
    interface_ref = relationship("HostInterface", backref="zabbix_problems")
