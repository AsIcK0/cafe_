from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from cafe.models.base import Base


class MenuItem(Base):
    """Позиция меню. Цена в копейках."""

    __tablename__ = "menu_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    category: Mapped[str] = mapped_column(String(50))
    price_kop: Mapped[int]
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (
        CheckConstraint("price_kop > 0", name="price_positive"),
        CheckConstraint("length(trim(name)) > 0", name="name_not_empty"),
    )

    def __repr__(self) -> str:
        return f"<MenuItem {self.name} {self.price_kop}>"
