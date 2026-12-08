"""Права ролей: каждая роль может только своё, проверка выполняется в сервисах."""
from __future__ import annotations

import pytest

from cafe.models import Role
from cafe.services.errors import PermissionDenied
from cafe.services.permissions import ROLE_PERMISSIONS, Action, can


def test_permission_matrix():
    assert ROLE_PERMISSIONS[Role.ADMIN] == {
        Action.MANAGE_EMPLOYEES, Action.MANAGE_SHIFTS, Action.VIEW_ALL_ORDERS,
        Action.EDIT_ORDER, Action.ADMIN_REPORTS, Action.VIEW_ORDER,
    }
    assert ROLE_PERMISSIONS[Role.WAITER] == {
        Action.WAITER_ORDERS, Action.CREATE_ORDER, Action.PAY_ORDER, Action.WAITER_REPORT, Action.VIEW_ORDER,
    }
    assert ROLE_PERMISSIONS[Role.COOK] == {Action.KITCHEN, Action.VIEW_ORDER}


def test_fired_user_has_no_rights(ctx, admin, staff):
    ctx.employees.fire_employee(admin, staff.waiters[0].id)
    fired = ctx.employees.get_employee(admin, staff.waiters[0].id)
    assert not any(can(fired, action) for action in Action)


def _calls(ctx, staff):
    """Действия администратора, вызванные от имени произвольного пользователя."""
    return {
        "list_employees": lambda u: ctx.employees.list_employees(u),
        "get_employee": lambda u: ctx.employees.get_employee(u, staff.cooks[0].id),
        "fire_employee": lambda u: ctx.employees.fire_employee(u, staff.cooks[0].id),
        "list_shifts": lambda u: ctx.shifts.list_shifts(u),
        "assignable_staff": lambda u: ctx.shifts.assignable_staff(u),
        "delete_shift": lambda u: ctx.shifts.delete_shift(u, 1),
        "list_all_orders": lambda u: ctx.orders.list_all_orders(u),
    }


@pytest.mark.parametrize("who", ["waiter", "cook"])
@pytest.mark.parametrize(
    "call",
    ["list_employees", "get_employee", "fire_employee", "list_shifts", "assignable_staff",
     "delete_shift", "list_all_orders"],
)
def test_admin_functions_denied_to_staff(ctx, staff, who, call):
    actor = staff.waiters[0] if who == "waiter" else staff.cooks[0]
    with pytest.raises(PermissionDenied):
        _calls(ctx, staff)[call](actor)


def test_waiter_functions_denied_to_cook_and_admin(ctx, admin, staff):
    for actor in (admin, staff.cooks[0]):
        with pytest.raises(PermissionDenied):
            ctx.orders.waiter_view(actor)


def test_kitchen_denied_to_admin(ctx, admin):
    with pytest.raises(PermissionDenied):
        ctx.orders.kitchen_view(admin)


def test_anonymous_denied(ctx):
    with pytest.raises(PermissionDenied):
        ctx.orders.list_menu(None)
