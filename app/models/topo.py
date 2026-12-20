from __future__ import annotations

from datetime import datetime
from sqlalchemy import Column, DateTime, Integer, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

class Topo(Base):
    __tablename__ = "topo"

    topo_id: Mapped[int] = mapped_column(
        Integer, 
        primary_key=True, 
        autoincrement=False
    )

    name : Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    area_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    topo_type: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default="route"
    )

    display_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="1"
    )

    view_box: Mapped[list[float]] = mapped_column(
        JSONB,
        nullable=False
    )

    revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="1"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )

    source_svg: Mapped[str | None] = mapped_column(
        Text,
        nullable=True   
    )

    source_svg_hash: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    image: Mapped["TopoImage | None"] = relationship(
        back_populates="topo",
        cascade="all, delete-orphan",
        passive_deletes=True
    )

    routes: Mapped[list["TopoRoute"]] = relationship(
        back_populates="topo",
        cascade="all, delete-orphan",
        passive_deletes=True
    )

    subareas: Mapped[list["TopoSubarea"]] = relationship(
        back_populates="topo",
        cascade="all, delete-orphan",
        passive_deletes=True
    )

    elements: Mapped[list["TopoElement"]] = relationship(
        back_populates="topo",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TopoElement.z_index"
    )