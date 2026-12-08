from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from cafe.models import CashReceipt, Order, OrderItem, OrderStatus


def _details():
    return (
        selectinload(Order.items).selectinload(OrderItem.menu_item),
        selectinload(Order.waiter),
        selectinload(Order.table),
        selectinload(Order.shift),
        selectinload(Order.receipt).selectinload(CashReceipt.waiter),
    )


class OrderRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, order_id: int) -> Order | None:
        stmt = select(Order).where(Order.id == order_id).options(*_details())
        return self.session.scalars(stmt).first()

    def list(
        self,
        *,
        shift_id: int | None = None,
        statuses: Iterable[OrderStatus] | None = None,
        waiter_id: int | None = None,
    ) -> list[Order]:
        stmt = select(Order).options(*_details())
        if shift_id is not None:
            stmt = stmt.where(Order.shift_id == shift_id)
        if statuses is not None:
            stmt = stmt.where(Order.status.in_(list(statuses)))
        if waiter_id is not None:
            stmt = stmt.where(Order.waiter_id == waiter_id)
        return list(self.session.scalars(stmt.order_by(Order.created_at.desc(), Order.id.desc())))

    def count_for_staff(self, shift_id: int, user_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(Order)
            .where(Order.shift_id == shift_id, Order.waiter_id == user_id)
        )
        return self.session.scalar(stmt) or 0

    def count_for_shift(self, shift_id: int) -> int:
        stmt = select(func.count()).select_from(Order).where(Order.shift_id == shift_id)
        return self.session.scalar(stmt) or 0

    def add(self, order: Order) -> Order:
        self.session.add(order)
        self.session.flush()
        return order
