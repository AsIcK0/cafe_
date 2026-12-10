"""Оплата и ПКО: создание в одной транзакции, номера, права."""
from __future__ import annotations

from datetime import timedelta

import pytest
from sqlite3 import IntegrityError

from cafe.models import OrderStatus, PaymentMethod
from cafe.repositories import OrderRepository
from cafe.repositories import receipts as receipts_module
from cafe.services.errors import BusinessRuleError, NotFoundError, PermissionDenied

from tests.conftest import NOW


@pytest.fixture
def shift(make_shift):
    return make_shift()


@pytest.fixture
def ready_order(shift, staff, table_ids, insert_order):
    return insert_order(shift, staff.waiters[0], table_ids[0], OrderStatus.READY)


def _receipt_count(ctx) -> int:
    with ctx.db.read() as conn:
        return conn.execute("SELECT count(*) FROM cash_receipts").fetchone()[0]


def test_payment_creates_receipt_and_marks_paid(ctx, staff, ready_order):
    order = ctx.payments.pay_order(staff.waiters[0], ready_order, PaymentMethod.CASH)
    assert order.status == OrderStatus.PAID
    assert order.paid_at == NOW
    r = order.receipt
    assert r is not None
    assert r.number == 1
    assert r.order_id == order.id
    assert r.amount_kop == order.total_kop > 0
    assert r.payment_method == PaymentMethod.CASH
    assert r.waiter_id == staff.waiters[0].id
    assert r.created_at == NOW


def test_receipt_numbers_are_sequential(ctx, staff, shift, table_ids, insert_order):
    w = staff.waiters[0]
    ids = [insert_order(shift, w, table_ids[0], OrderStatus.READY) for _ in range(3)]
    numbers = [ctx.payments.pay_order(w, i, PaymentMethod.CARD).receipt.number for i in ids]
    assert numbers == [1, 2, 3]


def test_card_payment(ctx, staff, ready_order):
    assert ctx.payments.pay_order(staff.waiters[0], ready_order, PaymentMethod.CARD).receipt.payment_method \
        == PaymentMethod.CARD


def test_cannot_pay_twice(ctx, staff, ready_order):
    ctx.payments.pay_order(staff.waiters[0], ready_order, PaymentMethod.CASH)
    with pytest.raises(BusinessRuleError, match="уже оплачен"):
        ctx.payments.pay_order(staff.waiters[0], ready_order, PaymentMethod.CASH)
    assert _receipt_count(ctx) == 1


@pytest.mark.parametrize("status", [OrderStatus.ACCEPTED, OrderStatus.COOKING])
def test_only_ready_order_can_be_paid(ctx, staff, shift, table_ids, insert_order, status):
    order_id = insert_order(shift, staff.waiters[0], table_ids[0], status)
    with pytest.raises(BusinessRuleError, match="только готовый"):
        ctx.payments.pay_order(staff.waiters[0], order_id, PaymentMethod.CASH)
    assert _receipt_count(ctx) == 0


def test_other_waiter_cannot_pay(ctx, staff, ready_order):
    with pytest.raises(PermissionDenied, match="своему"):
        ctx.payments.pay_order(staff.waiters[1], ready_order, PaymentMethod.CASH)


@pytest.mark.parametrize("who", ["admin", "cook"])
def test_admin_and_cook_cannot_pay(ctx, admin, staff, ready_order, who):
    actor = admin if who == "admin" else staff.cooks[0]
    with pytest.raises(PermissionDenied):
        ctx.payments.pay_order(actor, ready_order, PaymentMethod.CASH)


def test_payment_method_required(ctx, staff, ready_order):
    with pytest.raises(BusinessRuleError, match="способ оплаты"):
        ctx.payments.pay_order(staff.waiters[0], ready_order, None)  # type: ignore[arg-type]


def test_missing_order(ctx, staff, shift):
    with pytest.raises(NotFoundError):
        ctx.payments.pay_order(staff.waiters[0], 999, PaymentMethod.CASH)


def test_waiter_pays_own_order_from_past_shift(ctx, clock, staff, make_shift, table_ids, insert_order):
    clock.set(NOW - timedelta(days=1))
    past = make_shift(day=(NOW - timedelta(days=1)).date())
    order_id = insert_order(past, staff.waiters[0], table_ids[0], OrderStatus.READY)
    clock.set(NOW + timedelta(days=1))  # активной смены нет
    assert ctx.payments.pay_order(staff.waiters[0], order_id, PaymentMethod.CASH).status == OrderStatus.PAID


def test_receipt_and_status_in_one_transaction(ctx, staff, shift, table_ids, insert_order, monkeypatch):
    """Если запись ПКО не удалась, статус заказа не меняется."""
    first = insert_order(shift, staff.waiters[0], table_ids[0], OrderStatus.READY)
    second = insert_order(shift, staff.waiters[0], table_ids[1], OrderStatus.READY)
    ctx.payments.pay_order(staff.waiters[0], first, PaymentMethod.CASH)
    # принудительно выдаём уже занятый номер ПКО -> нарушение UNIQUE при записи
    monkeypatch.setattr(receipts_module.ReceiptRepository, "next_number", lambda self: 1)
    with pytest.raises(IntegrityError):
        ctx.payments.pay_order(staff.waiters[0], second, PaymentMethod.CASH)
    with ctx.db.read() as conn:
        order = OrderRepository(conn).get(second)
        assert order.status == OrderStatus.READY and order.paid_at is None
    assert _receipt_count(ctx) == 1


def test_status_failure_rolls_back_receipt(ctx, staff, ready_order, monkeypatch):
    """Если после создания ПКО что-то пошло не так, ПКО не сохраняется."""
    from cafe.services import payment_service

    original_info = payment_service.log.info

    def boom(*args, **kwargs):
        raise RuntimeError("сбой после записи ПКО")

    monkeypatch.setattr(payment_service.log, "info", boom)
    with pytest.raises(RuntimeError):
        ctx.payments.pay_order(staff.waiters[0], ready_order, PaymentMethod.CASH)
    monkeypatch.setattr(payment_service.log, "info", original_info)
    assert _receipt_count(ctx) == 0
    with ctx.db.read() as conn:
        assert OrderRepository(conn).get(ready_order).status == OrderStatus.READY


def test_paid_order_not_editable_by_admin(ctx, admin, staff, ready_order):
    from cafe.services.order_service import OrderData, OrderLine

    order = ctx.payments.pay_order(staff.waiters[0], ready_order, PaymentMethod.CASH)
    with pytest.raises(BusinessRuleError):
        ctx.orders.update_order(admin, order.id, OrderData(order.table_id, 1,
                                                           [OrderLine(order.items[0].menu_item_id, 1)]))
