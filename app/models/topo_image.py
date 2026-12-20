from __future__ import annotations

from sqlalchemy import Integer, Text, ForeignKey, LargeBinary
from sqlalchemy.dialects.postgresql import ARRAY, DOUBLE_PRECISION
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class TopoImage(Base):
    """Represents an image associated with a topo."""

    __tablename__ = "topo_image"

    topo_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("topo.topo.topo_id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False
    )

    image_data: Mapped[bytes] = mapped_column(
        LargeBinary,
        nullable=False,
        deferred=True
    )

    mime_type: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    width_px: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    height_px: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    image_pixel_to_svg_matrix: Mapped[list[float]] = mapped_column(
        ARRAY(DOUBLE_PRECISION),
        nullable=False
    )

    sha256: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    topo: Mapped["Topo"] = relationship(
        back_populates="image"
    )