from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from storage.database import Base


class Template(Base):
    __tablename__ = "templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    category: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    host_links = relationship("HostTemplate", back_populates="template_ref", cascade="all, delete-orphan")

    # Backward-compatible transient alias for legacy code paths.
    @property
    def zabbix_template_id(self) -> str:
        return str(self.id)

    @zabbix_template_id.setter
    def zabbix_template_id(self, value: str | None) -> None:
        _ = value
