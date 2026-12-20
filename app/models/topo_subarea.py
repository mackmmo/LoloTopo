from __future__ import annotations

from sqlalchemy import Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

class TopoSubarea(Base):
    """Associates a topo with a climbing subarea."""

    __tablename__ = "topo_subarea"

    topo_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("topo.topo.topo_id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False
    )

    subarea_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=False
    )

    display_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="1"
    )

    topo: Mapped["Topo"] = relationship(
        back_populates="subareas"
    )