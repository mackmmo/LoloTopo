from __future__ import annotations

from typing import Any

from sqlalchemy import Integer, Text, ForeignKey, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

class TopoElement(Base):
    """An individual drawable element within a topo."""

    __tablename__ = "topo_element"

    topo_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("topo.topo.topo_id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False
    )

    element_id: Mapped[str] = mapped_column(
        Text,
        primary_key=True
    )

    element_type: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    geometry: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False
    )

    style: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb")
    )

    label: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    z_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="0"
    )

    topo: Mapped["Topo"] = relationship(
        back_populates="elements"
    )

    route_links: Mapped[list["ElementRoute"]] = relationship(
        back_populates="element",
        cascade="all, delete-orphan",
        passive_deletes=True
    )