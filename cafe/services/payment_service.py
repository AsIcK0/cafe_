"""Оплата заказа: создание ПКО и перевод заказа в «оплачен» в одной транзакции."""
from __future__ import annotations

import logging

from cafe.db import SessionFactory
from cafe.models import CashReceipt, Order, OrderStatus, PaymentMethod, User
from cafe.repositories import OrderRepository, ReceiptRepository
from cafe.services.clock import Clock
from cafe.services.errors import BusinessRuleError, NotFoundError, PermissionDenied
from cafe.services.order_status import is_allowed
from cafe.services.permissions import Action, require

log = logging.getLogger(__name__)


class PaymentService:
    def __init__(self, session_factory: SessionFactory, clock: Clock) -> None:
        self._sf = session_factory
        self._clock = clock

    def pay_order(self, actor: User, order_id: int, method: PaymentMethod) -> Order:
        """Единственный способ перевести заказ в «оплачен».

        ПКО и смена статуса записываются в одной транзакции: при любой ошибке
        не сохраняется ни то, ни другое. Возвращает оплаченный заказ с ПКО.
        """
        if not isinstance(method, PaymentMethod):
            raise BusinessRuleError("Выберите способ оплаты: наличный или безналичный.")
        with self._sf.begin() as session:
            waiter = require(session, actor, Action.PAY_ORDER)
            orders = OrderRepository(session)
            order = orders.get(order_id)
            if order is None:
                raise NotFoundError("Заказ не найден.")
            if order.waiter_id != waiter.id:
                raise PermissionDenied("Принять оплату можно только по своему заказу.")
            if order.status == OrderStatus.PAID:
                raise BusinessRuleError("Заказ уже оплачен.")
            if not is_allowed(order.status, OrderStatus.PAID, waiter.role):
                raise BusinessRuleError(
                    f"Оплатить можно только готовый заказ. Текущий статус: «{order.status.label}»."
                )
            amount = order.total_kop
            if amount <= 0:
                raise BusinessRuleError("Сумма заказа должна быть больше нуля.")

            now = self._clock.now()
            receipts = ReceiptRepository(session)
            receipt = receipts.add(CashReceipt(
                number=receipts.next_number(),
                order_id=order.id,
                amount_kop=amount,
                payment_method=method,
                waiter_id=waiter.id,
                created_at=now,
            ))
            order.status = OrderStatus.PAID
            order.paid_at = now
            order.updated_at = now
            session.flush()
            log.info("%s принял оплату заказа %d: ПКО № %d, %d коп., %s",
                     waiter.login, order.id, receipt.number, amount, method)
        with self._sf() as session:
            paid = OrderRepository(session).get(order_id)
            assert paid is not None
            return paid
