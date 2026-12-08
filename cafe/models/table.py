from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from cafe.models.base import Base

if TYPE_CHECKING:
    from cafe.models.shift import Shift
    from cafe.models.user import User


class CafeTable(Base):
    """Столик в зале."""

    __tablename__ = "tables"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(unique=True)
    seats: Mapped[int]

    __table_args__ = (
        CheckConstraint("number > 0", name="number_positive"),
        CheckConstraint("seats > 0", name="seats_positive"),
    )

    def __repr__(self) -> str:
        return f"<CafeTable №{self.number}>"


class TableAssignment(Base):
    """Закрепление столика за официантом в смене."""

    __tablename__ = "table_assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    shift_id: Mapped[int] = mapped_column(ForeignKey("shifts.id", ondelete="CASCADE"))
    table_id: Mapped[int] = mapped_column(ForeignKey("tables.id"))
    waiter_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    shift: Mapped[Shift] = relationship(back_populates="table_assignments")
    table: Mapped[CafeTable] = relationship()
    waiter: Mapped[User] = relationship(foreign_keys=[waiter_id])

    __table_args__ = (
        # официант должен входить в состав этой смены
        ForeignKeyConstraint(
            ["shift_id", "waiter_id"],
            ["shift_staff.shift_id", "shift_staff.user_id"],
            ondelete="CASCADE",
        ),
        # один столик в смене закреплён только за одним официантом
        UniqueConstraint("shift_id", "table_id"),
    )
