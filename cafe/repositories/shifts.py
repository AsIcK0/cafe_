from __future__ import annotations

import sqlite3
from datetime import datetime

from cafe.db import dt_from_db, dt_to_db
from cafe.models import Shift, ShiftStaff, TableAssignment
from cafe.repositories.tables import TableRepository
from cafe.repositories.users import UserRepository


class ShiftRepository:
    """Смены загружаются вместе с составом и закреплением столиков."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    # ---------------------------------------------------------------- чтение

    def _load(self, where: str = "", params: tuple | list = (), order: str = "start_at") -> list[Shift]:
        rows = self.conn.execute(f"SELECT * FROM shifts {where} ORDER BY {order}", params).fetchall()
        shifts = [
            Shift(id=r["id"], start_at=dt_from_db(r["start_at"]), end_at=dt_from_db(r["end_at"]),
                  created_by_id=r["created_by_id"], created_at=dt_from_db(r["created_at"]))
            for r in rows
        ]
        if not shifts:
            return shifts
        by_id = {s.id: s for s in shifts}
        marks = ",".join("?" * len(by_id))
        ids = list(by_id)
        staff_rows = self.conn.execute(
            f"SELECT shift_id, user_id FROM shift_staff WHERE shift_id IN ({marks})", ids
        ).fetchall()
        assign_rows = self.conn.execute(
            f"SELECT * FROM table_assignments WHERE shift_id IN ({marks}) ORDER BY id", ids
        ).fetchall()
        users = UserRepository(self.conn).get_many(
            [r["user_id"] for r in staff_rows] + [r["waiter_id"] for r in assign_rows]
        )
        tables = TableRepository(self.conn).get_many(r["table_id"] for r in assign_rows)
        for r in staff_rows:
            by_id[r["shift_id"]].staff.append(ShiftStaff(r["shift_id"], r["user_id"], users[r["user_id"]]))
        for r in assign_rows:
            by_id[r["shift_id"]].table_assignments.append(TableAssignment(
                id=r["id"], shift_id=r["shift_id"], table_id=r["table_id"], waiter_id=r["waiter_id"],
                table=tables[r["table_id"]], waiter=users[r["waiter_id"]],
            ))
        return shifts

    def get(self, shift_id: int) -> Shift | None:
        found = self._load("WHERE id = ?", (shift_id,))
        return found[0] if found else None

    def get_many(self, ids) -> dict[int, Shift]:
        ids = list(set(ids))
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        return {s.id: s for s in self._load(f"WHERE id IN ({marks})", ids)}

    def list_all(self) -> list[Shift]:
        return self._load(order="start_at DESC")

    def find_overlapping(self, start_at: datetime, end_at: datetime, exclude_id: int | None = None) -> list[Shift]:
        return self._load("WHERE start_at < ? AND end_at > ? AND id IS NOT ?",
                          (dt_to_db(end_at), dt_to_db(start_at), exclude_id))

    def find_active(self, moment: datetime) -> Shift | None:
        m = dt_to_db(moment)
        found = self._load("WHERE start_at <= ? AND end_at > ?", (m, m))
        return found[0] if found else None

    def _for_user(self, user_id: int, condition: str, moment: datetime, order: str = "start_at") -> list[Shift]:
        return self._load(
            f"WHERE id IN (SELECT shift_id FROM shift_staff WHERE user_id = ?) AND {condition}",
            (user_id, dt_to_db(moment)), order=order,
        )

    def future_for_user(self, user_id: int, moment: datetime) -> list[Shift]:
        """Смены сотрудника, которые ещё не начались."""
        return self._for_user(user_id, "start_at > ?", moment)

    def unfinished_for_user(self, user_id: int, moment: datetime) -> list[Shift]:
        """Текущие и будущие смены сотрудника."""
        return self._for_user(user_id, "end_at > ?", moment)

    def started_for_user(self, user_id: int, moment: datetime) -> list[Shift]:
        """Начавшиеся (текущая и прошедшие) смены сотрудника, новые первыми."""
        return self._for_user(user_id, "start_at <= ?", moment, order="start_at DESC")

    # ---------------------------------------------------------------- изменение

    def add(self, start_at: datetime, end_at: datetime, created_by_id: int, created_at: datetime) -> int:
        return self.conn.execute(
            "INSERT INTO shifts (start_at, end_at, created_by_id, created_at) VALUES (?, ?, ?, ?)",
            (dt_to_db(start_at), dt_to_db(end_at), created_by_id, dt_to_db(created_at)),
        ).lastrowid

    def update_times(self, shift_id: int, start_at: datetime, end_at: datetime) -> None:
        self.conn.execute("UPDATE shifts SET start_at = ?, end_at = ? WHERE id = ?",
                          (dt_to_db(start_at), dt_to_db(end_at), shift_id))

    def replace_staff(self, shift_id: int, user_ids: list[int], assignments: dict[int, int]) -> None:
        """Записывает состав и закрепления. Порядок важен из-за ограничений целостности."""
        self.conn.execute("DELETE FROM table_assignments WHERE shift_id = ?", (shift_id,))
        current = {r[0] for r in self.conn.execute("SELECT user_id FROM shift_staff WHERE shift_id = ?", (shift_id,))}
        for user_id in current - set(user_ids):
            self.conn.execute("DELETE FROM shift_staff WHERE shift_id = ? AND user_id = ?", (shift_id, user_id))
        for user_id in user_ids:
            if user_id not in current:
                self.conn.execute("INSERT INTO shift_staff (shift_id, user_id) VALUES (?, ?)", (shift_id, user_id))
        for table_id, waiter_id in assignments.items():
            self.conn.execute(
                "INSERT INTO table_assignments (shift_id, table_id, waiter_id) VALUES (?, ?, ?)",
                (shift_id, table_id, waiter_id),
            )

    def remove_user(self, shift_id: int, user_id: int) -> None:
        self.conn.execute("DELETE FROM table_assignments WHERE shift_id = ? AND waiter_id = ?", (shift_id, user_id))
        self.conn.execute("DELETE FROM shift_staff WHERE shift_id = ? AND user_id = ?", (shift_id, user_id))

    def delete(self, shift_id: int) -> None:
        self.conn.execute("DELETE FROM shifts WHERE id = ?", (shift_id,))
