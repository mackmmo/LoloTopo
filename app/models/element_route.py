from __future__ import annotations

from sqlalchemy import Integer, Text, ForeignKeyConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

class ElementRoute(Base):
    """Associates a topo element with a climbing route."""

    __tablename__ = "element_route"

    topo_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=False
    )

    element_id: Mapped[str] = mapped_column(
        Text,
        primary_key=True
    )

    route_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=False
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["topo_id", "element_id"],
            [
                "topo.topo_element.topo_id",
                "topo.topo_element.element_id"
            ],
            ondelete="CASCADE"
        ),

        ForeignKeyConstraint(
            ["topo_id", "route_id"],
            [
                "topo.topo_route.topo_id",
                "topo.topo_route.route_id"
            ],
            ondelete="CASCADE"
        ),
    )

    element: Mapped["TopoElement"] = relationship(
        back_populates="route_links"
    )

    topo_route: Mapped["TopoRoute"] = relationship(
        back_populates="element_links",
        viewonly=True
    )