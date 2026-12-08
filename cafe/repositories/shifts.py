from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from cafe.models import Shift, ShiftStaff, TableAssignment


def _details():
    return (
        selectinload(Shift.staff).selectinload(ShiftStaff.user),
        selectinload(Shift.table_assignments).selectinload(TableAssignment.table),
        selectinload(Shift.table_assignments).selectinload(TableAssignment.waiter),
    )


class ShiftRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, shift_id: int) -> Shift | None:
        stmt = select(Shift).where(Shift.id == shift_id).options(*_details())
        return self.session.scalars(stmt).first()

    def list_all(self) -> list[Shift]:
        stmt = select(Shift).options(*_details()).order_by(Shift.start_at.desc())
        return list(self.session.scalars(stmt))

    def find_overlapping(self, start_at: datetime, end_at: datetime, exclude_id: int | None = None) -> list[Shift]:
        stmt = select(Shift).where(Shift.start_at < end_at, Shift.end_at > start_at)
        if exclude_id is not None:
            stmt = stmt.where(Shift.id != exclude_id)
        return list(self.session.scalars(stmt.order_by(Shift.start_at)))

    def find_active(self, moment: datetime) -> Shift | None:
        stmt = (
            select(Shift)
            .where(Shift.start_at <= moment, Shift.end_at > moment)
            .options(*_details())
            .order_by(Shift.start_at)
        )
        return self.session.scalars(stmt).first()

    def future_for_user(self, user_id: int, moment: datetime) -> list[Shift]:
        """Смены сотрудника, которые ещё не начались."""
        stmt = (
            select(Shift)
            .join(ShiftStaff, ShiftStaff.shift_id == Shift.id)
            .where(ShiftStaff.user_id == user_id, Shift.start_at > moment)
            .options(*_details())
            .order_by(Shift.start_at)
        )
        return list(self.session.scalars(stmt))

    def unfinished_for_user(self, user_id: int, moment: datetime) -> list[Shift]:
        """Текущие и будущие смены сотрудника."""
        stmt = (
            select(Shift)
            .join(ShiftStaff, ShiftStaff.shift_id == Shift.id)
            .where(ShiftStaff.user_id == user_id, Shift.end_at > moment)
            .order_by(Shift.start_at)
        )
        return list(self.session.scalars(stmt))

    def started_for_user(self, user_id: int, moment: datetime) -> list[Shift]:
        """Начавшиеся (текущая и прошедшие) смены сотрудника, новые первыми."""
        stmt = (
            select(Shift)
            .join(ShiftStaff, ShiftStaff.shift_id == Shift.id)
            .where(ShiftStaff.user_id == user_id, Shift.start_at <= moment)
            .order_by(Shift.start_at.desc())
        )
        return list(self.session.scalars(stmt))

    def add(self, shift: Shift) -> Shift:
        self.session.add(shift)
        self.session.flush()
        return shift

    def delete(self, shift: Shift) -> None:
        # закрепления удаляем первыми: они ссылаются на состав смены
        shift.table_assignments.clear()
        self.session.flush()
        self.session.delete(shift)
        self.session.flush()
