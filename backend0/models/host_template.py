from sqlalchemy import DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from storage.database import Base


class HostTemplate(Base):
    __tablename__ = "host_templates"

    host_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("hosts.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
        index=True,
    )
    template_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("templates.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
        index=True,
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    host_ref = relationship("Host", backref="host_templates")
    template_ref = relationship("Template", back_populates="host_links")
