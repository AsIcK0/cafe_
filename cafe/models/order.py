from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from cafe.models.base import Base, enum_type
from cafe.models.enums import OrderStatus

if TYPE_CHECKING:
    from cafe.models.menu import MenuItem
    from cafe.models.receipt import CashReceipt
    from cafe.models.shift import Shift
    from cafe.models.table import CafeTable
    from cafe.models.user import User


class Order(Base):
    """Заказ клиентов. Номер заказа — id."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    shift_id: Mapped[int] = mapped_column(ForeignKey("shifts.id", ondelete="RESTRICT"))
    waiter_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    table_id: Mapped[int] = mapped_column(ForeignKey("tables.id"))
    guests_count: Mapped[int]
    status: Mapped[OrderStatus] = mapped_column(
        enum_type(OrderStatus, "order_status"), default=OrderStatus.ACCEPTED
    )
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)

    shift: Mapped[Shift] = relationship()
    waiter: Mapped[User] = relationship(foreign_keys=[waiter_id])
    table: Mapped[CafeTable] = relationship()
    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="OrderItem.id"
    )
    receipt: Mapped[CashReceipt | None] = relationship(back_populates="order", uselist=False)

    __table_args__ = (
        # официант заказа должен входить в состав смены заказа
        ForeignKeyConstraint(
            ["shift_id", "waiter_id"],
            ["shift_staff.shift_id", "shift_staff.user_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("guests_count >= 1", name="guests_positive"),
        CheckConstraint(
            "(status = 'paid' AND paid_at IS NOT NULL) OR (status <> 'paid' AND paid_at IS NULL)",
            name="paid_at_consistent",
        ),
        Index("ix_orders_shift_status", "shift_id", "status"),
        Index("ix_orders_waiter_status", "waiter_id", "status"),
    )

    @property
    def total_kop(self) -> int:
        return sum(item.line_total_kop for item in self.items)

    @property
    def is_paid(self) -> bool:
        return self.status == OrderStatus.PAID

    def __repr__(self) -> str:
        return f"<Order {self.id} {self.status}>"


class OrderItem(Base):
    """Позиция заказа с ценой, зафиксированной на момент заказа."""

    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"))
    quantity: Mapped[int]
    unit_price_kop: Mapped[int]

    order: Mapped[Order] = relationship(back_populates="items")
    menu_item: Mapped[MenuItem] = relationship()

    __table_args__ = (
        CheckConstraint("quantity >= 1", name="quantity_positive"),
        CheckConstraint("unit_price_kop >= 0", name="price_not_negative"),
        UniqueConstraint("order_id", "menu_item_id"),
    )

    @property
    def line_total_kop(self) -> int:
        return self.quantity * self.unit_price_kop
