"""Заказы в разделе администратора: список с фильтрами, карточка, редактирование."""
from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import update

from cafe.models import MenuItem, OrderStatus
from cafe.services.errors import BusinessRuleError, PermissionDenied, ValidationError
from cafe.services.order_service import OrderData, OrderLine

from tests.conftest import NOW


@pytest.fixture
def setup(ctx, admin, staff, make_shift, table_ids, insert_order):
    shift = make_shift()
    other = make_shift(day=NOW.date() + timedelta(days=1))
    w = staff.waiters[0]
    ids = {
        "accepted": insert_order(shift, w, table_ids[0]),
        "ready": insert_order(shift, w, table_ids[1], status=OrderStatus.READY),
        "paid": insert_order(shift, w, table_ids[1], status=OrderStatus.PAID),
    }
    return shift, other, ids


def _data(order, **overrides) -> OrderData:
    values = dict(
        table_id=order.table_id,
        guests_count=order.guests_count,
        items=[OrderLine(i.menu_item_id, i.quantity) for i in order.items],
    )
    values.update(overrides)
    return OrderData(**values)


def test_list_filters(ctx, admin, setup):
    shift, other, ids = setup
    assert len(ctx.orders.list_all_orders(admin)) == 3
    assert len(ctx.orders.list_all_orders(admin, shift_id=shift.id)) == 3
    assert ctx.orders.list_all_orders(admin, shift_id=other.id) == []
    ready = ctx.orders.list_all_orders(admin, status=OrderStatus.READY)
    assert [o.id for o in ready] == [ids["ready"]]


def test_waiter_cannot_list_all(ctx, staff, setup):
    with pytest.raises(PermissionDenied):
        ctx.orders.list_all_orders(staff.waiters[0])


def test_order_card_has_details(ctx, admin, setup):
    order = ctx.orders.get_order(admin, setup[2]["accepted"])
    assert order.waiter.login == "waiter1"
    assert order.table.number == 1
    assert len(order.items) == 2
    assert order.total_kop == sum(i.quantity * i.unit_price_kop for i in order.items)


def test_edit_guests_and_table_keeps_status(ctx, admin, setup, table_ids):
    order = ctx.orders.get_order(admin, setup[2]["ready"])
    result = ctx.orders.update_order(admin, order.id, _data(order, guests_count=5, table_id=table_ids[5]))
    assert result.order.status == OrderStatus.READY
    assert result.status_reset is False
    assert result.order.guests_count == 5 and result.order.table_id == table_ids[5]


def test_edit_items_resets_status(ctx, admin, setup, menu_ids):
    order = ctx.orders.get_order(admin, setup[2]["ready"])
    items = [*_data(order).items, OrderLine(menu_ids[5], 1)]
    result = ctx.orders.update_order(admin, order.id, _data(order, items=items))
    assert result.order.status == OrderStatus.ACCEPTED
    assert result.status_reset is True
    assert len(result.order.items) == 3


def test_edit_quantity_resets_status(ctx, admin, setup):
    order = ctx.orders.get_order(admin, setup[2]["ready"])
    first = order.items[0]
    items = [OrderLine(first.menu_item_id, first.quantity + 1), *[OrderLine(i.menu_item_id, i.quantity) for i in order.items[1:]]]
    assert ctx.orders.update_order(admin, order.id, _data(order, items=items)).order.status == OrderStatus.ACCEPTED


def test_paid_order_not_editable(ctx, admin, setup):
    order = ctx.orders.get_order(admin, setup[2]["paid"])
    with pytest.raises(BusinessRuleError, match="Оплаченный"):
        ctx.orders.update_order(admin, order.id, _data(order, guests_count=3))


def test_edit_requires_items_and_guests(ctx, admin, setup):
    order = ctx.orders.get_order(admin, setup[2]["accepted"])
    with pytest.raises(ValidationError) as info:
        ctx.orders.update_order(admin, order.id, _data(order, items=[], guests_count=0, table_id=None))
    assert {"items", "guests", "table"} <= set(info.value.field_errors)


def test_existing_item_keeps_price_new_item_gets_current(ctx, admin, setup, menu_ids):
    order = ctx.orders.get_order(admin, setup[2]["accepted"])
    old_price = order.items[0].unit_price_kop
    with ctx.session_factory.begin() as s:
        s.execute(update(MenuItem).values(price_kop=MenuItem.price_kop + 1000))
    items = [*_data(order).items, OrderLine(menu_ids[6], 1)]
    result = ctx.orders.update_order(admin, order.id, _data(order, items=items))
    prices = {i.menu_item_id: i.unit_price_kop for i in result.order.items}
    assert prices[order.items[0].menu_item_id] == old_price
    with ctx.session_factory() as s:
        assert prices[menu_ids[6]] == s.get(MenuItem, menu_ids[6]).price_kop


def test_waiter_cannot_use_admin_edit(ctx, staff, setup):
    with pytest.raises(PermissionDenied):
        ctx.orders.update_order(staff.waiters[0], setup[2]["accepted"], OrderData(None, 1, []))
