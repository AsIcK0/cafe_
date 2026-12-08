"""Заказы официанта: создание, список, доступ к карточке."""
from __future__ import annotations

from datetime import timedelta

import pytest

from cafe.models import OrderStatus
from cafe.services.errors import BusinessRuleError, PermissionDenied, ValidationError
from cafe.services.order_service import OrderData, OrderLine

from tests.conftest import NOW

YESTERDAY = NOW.date() - timedelta(days=1)


@pytest.fixture
def shift(make_shift):
    """Активная смена: waiter1 — столики 1,2; waiter2 — столики 3,4."""
    return make_shift()


def _data(table_id, menu_ids, guests=2, items=None):
    items = items if items is not None else [OrderLine(menu_ids[0], 2), OrderLine(menu_ids[3], 1)]
    return OrderData(table_id=table_id, guests_count=guests, items=items)


# ---------------------------------------------------------------- создание

def test_waiter_creates_order(ctx, staff, shift, table_ids, menu_ids):
    order = ctx.orders.create_order(staff.waiters[0], _data(table_ids[0], menu_ids))
    assert order.status == OrderStatus.ACCEPTED
    assert order.shift_id == shift.id and order.waiter_id == staff.waiters[0].id
    assert order.created_at == NOW
    assert len(order.items) == 2
    assert all(i.unit_price_kop == i.menu_item.price_kop for i in order.items)


def test_duplicate_lines_merged(ctx, staff, shift, table_ids, menu_ids):
    items = [OrderLine(menu_ids[0], 1), OrderLine(menu_ids[0], 2)]
    order = ctx.orders.create_order(staff.waiters[0], _data(table_ids[0], menu_ids, items=items))
    assert [(i.menu_item_id, i.quantity) for i in order.items] == [(menu_ids[0], 3)]


def test_no_active_shift(ctx, clock, staff, shift, table_ids, menu_ids):
    clock.set(NOW + timedelta(hours=12))  # смена закончилась в 21:00
    with pytest.raises(BusinessRuleError, match="нет активной смены"):
        ctx.orders.create_order(staff.waiters[0], _data(table_ids[0], menu_ids))


def test_waiter_not_in_active_shift(ctx, staff, shift, table_ids, menu_ids):
    with pytest.raises(BusinessRuleError, match="не назначены"):
        ctx.orders.create_order(staff.waiters[3], _data(table_ids[0], menu_ids))


def test_table_of_other_waiter_rejected(ctx, staff, shift, table_ids, menu_ids):
    with pytest.raises(ValidationError, match="не закреплён за вами"):
        ctx.orders.create_order(staff.waiters[0], _data(table_ids[2], menu_ids))


def test_unassigned_table_rejected(ctx, staff, shift, table_ids, menu_ids):
    with pytest.raises(ValidationError, match="не закреплён за вами"):
        ctx.orders.create_order(staff.waiters[0], _data(table_ids[8], menu_ids))


@pytest.mark.parametrize(
    ("kwargs", "field"),
    [({"guests": 0}, "guests"), ({"items": []}, "items"), ({"table": None}, "table")],
)
def test_required_order_fields(ctx, staff, shift, table_ids, menu_ids, kwargs, field):
    table = kwargs.pop("table", table_ids[0])
    with pytest.raises(ValidationError) as info:
        ctx.orders.create_order(staff.waiters[0], _data(table, menu_ids, **kwargs))
    assert field in info.value.field_errors


def test_zero_quantity_rejected(ctx, staff, shift, table_ids, menu_ids):
    with pytest.raises(ValidationError):
        ctx.orders.create_order(staff.waiters[0], _data(table_ids[0], menu_ids, items=[OrderLine(menu_ids[0], 0)]))


@pytest.mark.parametrize("who", ["admin", "cook"])
def test_only_waiter_creates_orders(ctx, admin, staff, shift, table_ids, menu_ids, who):
    actor = admin if who == "admin" else staff.cooks[0]
    with pytest.raises(PermissionDenied):
        ctx.orders.create_order(actor, _data(table_ids[0], menu_ids))


# ---------------------------------------------------------------- список официанта

@pytest.fixture
def history(ctx, clock, staff, make_shift, table_ids, insert_order):
    """Вчерашняя смена с заказами разных официантов и сегодняшняя активная."""
    clock.set(NOW - timedelta(days=1))
    past = make_shift(day=YESTERDAY)
    clock.set(NOW)
    active = make_shift()
    w1, w2 = staff.waiters[:2]
    return {
        "past_mine_unpaid": insert_order(past, w1, table_ids[0], OrderStatus.READY),
        "past_mine_paid": insert_order(past, w1, table_ids[0], OrderStatus.PAID),
        "past_other_unpaid": insert_order(past, w2, table_ids[2], OrderStatus.READY),
        "active_mine": insert_order(active, w1, table_ids[1]),
        "active_other_paid": insert_order(active, w2, table_ids[3], OrderStatus.PAID),
    }


def test_waiter_view_contents(ctx, staff, history, table_ids):
    view = ctx.orders.waiter_view(staff.waiters[0])
    assert view.assigned is True
    assert [t.id for t in view.my_tables] == table_ids[:2]
    ids = {o.id for o in view.orders}
    assert ids == {history["past_mine_unpaid"], history["active_mine"], history["active_other_paid"]}


def test_waiter_view_not_assigned(ctx, staff, history):
    view = ctx.orders.waiter_view(staff.waiters[3])
    assert view.assigned is False and view.my_tables == []
    assert {o.id for o in view.orders} == {history["active_mine"], history["active_other_paid"]}


def test_waiter_card_access(ctx, staff, history):
    w1 = staff.waiters[0]
    assert ctx.orders.get_order(w1, history["past_mine_paid"]).id == history["past_mine_paid"]
    assert ctx.orders.get_order(w1, history["active_other_paid"]).id == history["active_other_paid"]
    with pytest.raises(PermissionDenied):
        ctx.orders.get_order(w1, history["past_other_unpaid"])


def test_cook_card_access(ctx, staff, history):
    cook = staff.cooks[0]
    assert ctx.orders.get_order(cook, history["active_mine"]).id == history["active_mine"]
    with pytest.raises(PermissionDenied):
        ctx.orders.get_order(cook, history["past_mine_unpaid"])


# ---------------------------------------------------------------- кухня

def test_kitchen_view(ctx, staff, history):
    view = ctx.orders.kitchen_view(staff.cooks[0])
    assert view.assigned is True
    assert [o.id for o in view.orders] == [history["active_mine"]]  # только неоплаченные активной смены


def test_kitchen_view_cook_not_in_shift(ctx, staff, history):
    view = ctx.orders.kitchen_view(staff.cooks[2])
    assert view.active_shift is not None and view.assigned is False and view.orders == []


def test_kitchen_view_without_active_shift(ctx, staff):
    view = ctx.orders.kitchen_view(staff.cooks[0])
    assert view.active_shift is None and view.orders == []


def test_waiter_cannot_open_kitchen(ctx, staff):
    with pytest.raises(PermissionDenied):
        ctx.orders.kitchen_view(staff.waiters[0])
