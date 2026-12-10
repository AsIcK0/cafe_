from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from cafe.models import CafeTable


def _table(row: sqlite3.Row) -> CafeTable:
    return CafeTable(id=row["id"], number=row["number"], seats=row["seats"])


class TableRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def get(self, table_id: int) -> CafeTable | None:
        row = self.conn.execute("SELECT * FROM tables WHERE id = ?", (table_id,)).fetchone()
        return _table(row) if row else None

    def get_many(self, ids: Iterable[int]) -> dict[int, CafeTable]:
        ids = list(set(ids))
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        return {r["id"]: _table(r) for r in self.conn.execute(f"SELECT * FROM tables WHERE id IN ({marks})", ids)}

    def get_by_number(self, number: int) -> CafeTable | None:
        row = self.conn.execute("SELECT * FROM tables WHERE number = ?", (number,)).fetchone()
        return _table(row) if row else None

    def list_all(self) -> list[CafeTable]:
        return [_table(r) for r in self.conn.execute("SELECT * FROM tables ORDER BY number")]

    def add(self, number: int, seats: int) -> int:
        return self.conn.execute("INSERT INTO tables (number, seats) VALUES (?, ?)", (number, seats)).lastrowid
