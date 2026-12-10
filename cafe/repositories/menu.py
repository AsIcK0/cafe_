from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from cafe.models import MenuItem


def _item(row: sqlite3.Row) -> MenuItem:
    return MenuItem(id=row["id"], name=row["name"], category=row["category"],
                    price_kop=row["price_kop"], is_active=bool(row["is_active"]))


class MenuRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def get(self, item_id: int) -> MenuItem | None:
        row = self.conn.execute("SELECT * FROM menu_items WHERE id = ?", (item_id,)).fetchone()
        return _item(row) if row else None

    def get_many(self, ids: Iterable[int]) -> dict[int, MenuItem]:
        ids = list(set(ids))
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        return {r["id"]: _item(r) for r in self.conn.execute(f"SELECT * FROM menu_items WHERE id IN ({marks})", ids)}

    def get_by_name(self, name: str) -> MenuItem | None:
        row = self.conn.execute("SELECT * FROM menu_items WHERE name = ?", (name,)).fetchone()
        return _item(row) if row else None

    def list_active(self) -> list[MenuItem]:
        rows = self.conn.execute("SELECT * FROM menu_items WHERE is_active = 1 ORDER BY category, name")
        return [_item(r) for r in rows]

    def add(self, name: str, category: str, price_kop: int) -> int:
        cur = self.conn.execute(
            "INSERT INTO menu_items (name, category, price_kop, is_active) VALUES (?, ?, ?, 1)",
            (name, category, price_kop),
        )
        return cur.lastrowid
