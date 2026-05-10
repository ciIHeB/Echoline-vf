from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from storage.database import Base


class HostGroup(Base):
    __tablename__ = "host_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)

    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    member_links = relationship("HostGroupMember", back_populates="group_ref", cascade="all, delete-orphan")

    # Backward-compatible transient alias for legacy code paths.
    @property
    def zabbix_group_id(self) -> str:
        return str(self.id)

    @zabbix_group_id.setter
    def zabbix_group_id(self, value: str | None) -> None:
        _ = value
