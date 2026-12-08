"""Переходы статусов заказа: принят → готовится → готов → оплачен."""
from __future__ import annotations

from datetime import timedelta

import pytest

from cafe.models import OrderStatus, Role
from cafe.services.errors import BusinessRuleError, PermissionDenied
from cafe.services.order_status import TRANSITIONS, is_allowed, next_kitchen_status

from tests.conftest import NOW

S = OrderStatus


def test_transition_table_matches_spec():
    assert TRANSITIONS == {
        (S.ACCEPTED, S.COOKING): Role.COOK,
        (S.COOKING, S.READY): Role.COOK,
        (S.READY, S.PAID): Role.WAITER,
    }


@pytest.mark.parametrize("src", list(S))
@pytest.mark.parametrize("dst", list(S))
@pytest.mark.parametrize("role", list(Role))
def test_all_other_transitions_forbidden(src, dst, role):
    expected = TRANSITIONS.get((src, dst)) == role
    assert is_allowed(src, dst, role) is expected


def test_next_kitchen_status():
    assert next_kitchen_status(S.ACCEPTED) == S.COOKING
    assert next_kitchen_status(S.COOKING) == S.READY
    assert next_kitchen_status(S.READY) is None
    assert next_kitchen_status(S.PAID) is None


@pytest.fixture
def order_id(make_shift, staff, table_ids, insert_order):
    shift = make_shift()
    return insert_order(shift, staff.waiters[0], table_ids[0])


def test_cook_moves_order_through_kitchen(ctx, staff, order_id):
    cook = staff.cooks[0]
    assert ctx.orders.change_status(cook, order_id, S.COOKING).status == S.COOKING
    assert ctx.orders.change_status(cook, order_id, S.READY).status == S.READY


def test_status_change_updates_timestamp(ctx, clock, staff, order_id):
    clock.advance(minutes=5)
    order = ctx.orders.change_status(staff.cooks[0], order_id, S.COOKING)
    assert order.updated_at == NOW + timedelta(minutes=5)


def test_skip_status_forbidden(ctx, staff, order_id):
    with pytest.raises(BusinessRuleError, match="запрещён"):
        ctx.orders.change_status(staff.cooks[0], order_id, S.READY)


def test_backward_transition_forbidden(ctx, staff, order_id):
    cook = staff.cooks[0]
    ctx.orders.change_status(cook, order_id, S.COOKING)
    with pytest.raises(BusinessRuleError):
        ctx.orders.change_status(cook, order_id, S.ACCEPTED)


@pytest.mark.parametrize("who", ["cook", "waiter", "admin"])
def test_paid_only_via_receipt(ctx, admin, staff, order_id, who):
    actor = {"cook": staff.cooks[0], "waiter": staff.waiters[0], "admin": admin}[who]
    with pytest.raises(BusinessRuleError, match="ПКО"):
        ctx.orders.change_status(actor, order_id, S.PAID)


@pytest.mark.parametrize("who", ["waiter", "admin"])
def test_only_cook_changes_kitchen_status(ctx, admin, staff, order_id, who):
    actor = staff.waiters[0] if who == "waiter" else admin
    with pytest.raises(BusinessRuleError, match="запрещён"):
        ctx.orders.change_status(actor, order_id, S.COOKING)


def test_cook_not_in_shift_cannot_change(ctx, staff, order_id):
    with pytest.raises(PermissionDenied):
        ctx.orders.change_status(staff.cooks[2], order_id, S.COOKING)


def test_order_of_finished_shift_not_changed_by_cook(ctx, clock, staff, order_id):
    clock.set(NOW + timedelta(hours=12))
    with pytest.raises(BusinessRuleError, match="активной смены"):
        ctx.orders.change_status(staff.cooks[0], order_id, S.COOKING)


def test_fired_cook_cannot_change(ctx, admin, staff, order_id):
    ctx.employees.fire_employee(admin, staff.cooks[0].id)
    with pytest.raises(PermissionDenied):
        ctx.orders.change_status(staff.cooks[0], order_id, S.COOKING)
