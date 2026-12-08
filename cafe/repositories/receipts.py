from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cafe.models import CashReceipt


class ReceiptRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def next_number(self) -> int:
        """Следующий сквозной номер ПКО."""
        return (self.session.scalar(select(func.max(CashReceipt.number))) or 0) + 1

    def get_by_order(self, order_id: int) -> CashReceipt | None:
        return self.session.scalars(select(CashReceipt).where(CashReceipt.order_id == order_id)).first()

    def add(self, receipt: CashReceipt) -> CashReceipt:
        self.session.add(receipt)
        self.session.flush()
        return receipt
