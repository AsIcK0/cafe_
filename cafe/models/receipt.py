from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from cafe.models.base import Base, enum_type
from cafe.models.enums import PaymentMethod

if TYPE_CHECKING:
    from cafe.models.order import Order
    from cafe.models.user import User


class CashReceipt(Base):
    """Приходно-кассовый ордер (ПКО)."""

    __tablename__ = "cash_receipts"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(unique=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    amount_kop: Mapped[int]
    payment_method: Mapped[PaymentMethod] = mapped_column(enum_type(PaymentMethod, "payment_method"))
    waiter_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime)

    order: Mapped[Order] = relationship(back_populates="receipt")
    waiter: Mapped[User] = relationship()

    __table_args__ = (
        CheckConstraint("amount_kop > 0", name="amount_positive"),
        CheckConstraint("number > 0", name="number_positive"),
    )
