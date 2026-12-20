from __future__ import annotations

from sqlalchemy import Integer, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

class TopoRoute(Base):
    """Associates a climbing route with a topo."""

    __tablename__ = "topo_route"

    topo_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("topo.topo.topo_id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False
    )

    route_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=False
    )

    topo_order: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    __table_args__ = (
        UniqueConstraint(
            "topo_id",
            "topo_order",
            deferrable=True,
            initially="IMMEDIATE"
        ),
    )

    topo: Mapped["Topo"] = relationship(
        back_populates="routes"
    )

    element_links: Mapped[list["ElementRoute"]] = relationship(
        back_populates="topo_route",
        viewonly=True
    )