from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from cafe.models.base import Base

if TYPE_CHECKING:
    from cafe.models.table import TableAssignment
    from cafe.models.user import User


class Shift(Base):
    """Рабочая смена. end_at может приходиться на следующие сутки (переход через полночь)."""

    __tablename__ = "shifts"

    id: Mapped[int] = mapped_column(primary_key=True)
    start_at: Mapped[datetime] = mapped_column(DateTime)
    end_at: Mapped[datetime] = mapped_column(DateTime)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime)

    created_by: Mapped[User] = relationship(foreign_keys=[created_by_id])
    staff: Mapped[list[ShiftStaff]] = relationship(
        back_populates="shift", cascade="all, delete-orphan"
    )
    table_assignments: Mapped[list[TableAssignment]] = relationship(
        back_populates="shift", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("end_at > start_at", name="end_after_start"),
        Index("ix_shifts_start_at", "start_at"),
    )

    def contains(self, moment: datetime) -> bool:
        return self.start_at <= moment < self.end_at

    def __repr__(self) -> str:
        return f"<Shift {self.id} {self.start_at:%d.%m.%Y %H:%M}–{self.end_at:%H:%M}>"


class ShiftStaff(Base):
    """Состав смены: официанты и повара."""

    __tablename__ = "shift_staff"

    shift_id: Mapped[int] = mapped_column(
        ForeignKey("shifts.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)

    shift: Mapped[Shift] = relationship(back_populates="staff")
    user: Mapped[User] = relationship()
