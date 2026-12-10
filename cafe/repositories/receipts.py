from __future__ import annotations

import sqlite3
from datetime import datetime

from cafe.db import dt_to_db
from cafe.models import PaymentMethod


class ReceiptRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def next_number(self) -> int:
        """Следующий сквозной номер ПКО."""
        return (self.conn.execute("SELECT max(number) FROM cash_receipts").fetchone()[0] or 0) + 1

    def add(self, *, number: int, order_id: int, amount_kop: int, payment_method: PaymentMethod,
            waiter_id: int, created_at: datetime) -> int:
        return self.conn.execute(
            "INSERT INTO cash_receipts (number, order_id, amount_kop, payment_method, waiter_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (number, order_id, amount_kop, payment_method.value, waiter_id, dt_to_db(created_at)),
        ).lastrowid
