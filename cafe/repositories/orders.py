from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from cafe.db import dt_from_db, dt_to_db
from cafe.models import CashReceipt, Order, OrderItem, OrderStatus, PaymentMethod
from cafe.repositories.menu import MenuRepository
from cafe.repositories.shifts import ShiftRepository
from cafe.repositories.tables import TableRepository
from cafe.repositories.users import UserRepository


class OrderRepository:
    """Заказы загружаются вместе со сменой, официантом, столиком, позициями и ПКО."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    # ---------------------------------------------------------------- чтение

    def _load(self, where: str = "", params: list | tuple = ()) -> list[Order]:
        rows = self.conn.execute(
            f"SELECT * FROM orders {where} ORDER BY created_at DESC, id DESC", params
        ).fetchall()
        if not rows:
            return []
        ids = [r["id"] for r in rows]
        marks = ",".join("?" * len(ids))
        item_rows = self.conn.execute(
            f"SELECT * FROM order_items WHERE order_id IN ({marks}) ORDER BY id", ids
        ).fetchall()
        receipt_rows = self.conn.execute(
            f"SELECT * FROM cash_receipts WHERE order_id IN ({marks})", ids
        ).fetchall()
        users = UserRepository(self.conn).get_many(
            [r["waiter_id"] for r in rows] + [r["waiter_id"] for r in receipt_rows]
        )
        tables = TableRepository(self.conn).get_many(r["table_id"] for r in rows)
        shifts = ShiftRepository(self.conn).get_many(r["shift_id"] for r in rows)
        menu = MenuRepository(self.conn).get_many(r["menu_item_id"] for r in item_rows)

        orders = {
            r["id"]: Order(
                id=r["id"], shift_id=r["shift_id"], waiter_id=r["waiter_id"], table_id=r["table_id"],
                guests_count=r["guests_count"], status=OrderStatus(r["status"]),
                created_at=dt_from_db(r["created_at"]), updated_at=dt_from_db(r["updated_at"]),
                paid_at=dt_from_db(r["paid_at"]), shift=shifts[r["shift_id"]],
                waiter=users[r["waiter_id"]], table=tables[r["table_id"]],
            )
            for r in rows
        }
        for r in item_rows:
            orders[r["order_id"]].items.append(OrderItem(
                id=r["id"], order_id=r["order_id"], menu_item_id=r["menu_item_id"], quantity=r["quantity"],
                unit_price_kop=r["unit_price_kop"], menu_item=menu[r["menu_item_id"]],
            ))
        for r in receipt_rows:
            orders[r["order_id"]].receipt = CashReceipt(
                id=r["id"], number=r["number"], order_id=r["order_id"], amount_kop=r["amount_kop"],
                payment_method=PaymentMethod(r["payment_method"]), waiter_id=r["waiter_id"],
                created_at=dt_from_db(r["created_at"]), waiter=users[r["waiter_id"]],
            )
        return list(orders.values())

    def get(self, order_id: int) -> Order | None:
        found = self._load("WHERE id = ?", (order_id,))
        return found[0] if found else None

    def list(
        self,
        *,
        shift_id: int | None = None,
        statuses: Iterable[OrderStatus] | None = None,
        waiter_id: int | None = None,
    ) -> list[Order]:
        conditions: list[str] = []
        params: list = []
        if shift_id is not None:
            conditions.append("shift_id = ?")
            params.append(shift_id)
        if statuses is not None:
            statuses = list(statuses)
            conditions.append(f"status IN ({','.join('?' * len(statuses))})")
            params += [s.value for s in statuses]
        if waiter_id is not None:
            conditions.append("waiter_id = ?")
            params.append(waiter_id)
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        return self._load(where, params)

    def count_for_staff(self, shift_id: int, user_id: int) -> int:
        return self.conn.execute(
            "SELECT count(*) FROM orders WHERE shift_id = ? AND waiter_id = ?", (shift_id, user_id)
        ).fetchone()[0]

    def count_for_shift(self, shift_id: int) -> int:
        return self.conn.execute("SELECT count(*) FROM orders WHERE shift_id = ?", (shift_id,)).fetchone()[0]

    # ---------------------------------------------------------------- изменение

    def add(self, *, shift_id: int, waiter_id: int, table_id: int, guests_count: int,
            status: OrderStatus, created_at) -> int:
        return self.conn.execute(
            "INSERT INTO orders (shift_id, waiter_id, table_id, guests_count, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (shift_id, waiter_id, table_id, guests_count, status.value, dt_to_db(created_at), dt_to_db(created_at)),
        ).lastrowid

    def update(self, order: Order) -> None:
        self.conn.execute(
            "UPDATE orders SET table_id = ?, guests_count = ?, status = ?, updated_at = ?, paid_at = ? WHERE id = ?",
            (order.table_id, order.guests_count, order.status.value, dt_to_db(order.updated_at),
             dt_to_db(order.paid_at), order.id),
        )

    def add_item(self, order_id: int, menu_item_id: int, quantity: int, unit_price_kop: int) -> None:
        self.conn.execute(
            "INSERT INTO order_items (order_id, menu_item_id, quantity, unit_price_kop) VALUES (?, ?, ?, ?)",
            (order_id, menu_item_id, quantity, unit_price_kop),
        )

    def set_item_quantity(self, order_id: int, menu_item_id: int, quantity: int) -> None:
        self.conn.execute("UPDATE order_items SET quantity = ? WHERE order_id = ? AND menu_item_id = ?",
                          (quantity, order_id, menu_item_id))

    def delete_item(self, order_id: int, menu_item_id: int) -> None:
        self.conn.execute("DELETE FROM order_items WHERE order_id = ? AND menu_item_id = ?", (order_id, menu_item_id))
