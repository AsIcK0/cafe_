"""Права ролей. Проверка выполняется в сервисах, а не только в интерфейсе."""
from __future__ import annotations

import sqlite3
from enum import StrEnum

from cafe.models import EmployeeStatus, Role, User
from cafe.repositories import UserRepository
from cafe.services.errors import PermissionDenied


class Action(StrEnum):
    MANAGE_EMPLOYEES = "manage_employees"
    MANAGE_SHIFTS = "manage_shifts"
    VIEW_ALL_ORDERS = "view_all_orders"
    EDIT_ORDER = "edit_order"
    ADMIN_REPORTS = "admin_reports"
    WAITER_ORDERS = "waiter_orders"
    CREATE_ORDER = "create_order"
    PAY_ORDER = "pay_order"
    WAITER_REPORT = "waiter_report"
    KITCHEN = "kitchen"
    VIEW_ORDER = "view_order"


ROLE_PERMISSIONS: dict[Role, frozenset[Action]] = {
    Role.ADMIN: frozenset({
        Action.MANAGE_EMPLOYEES,
        Action.MANAGE_SHIFTS,
        Action.VIEW_ALL_ORDERS,
        Action.EDIT_ORDER,
        Action.ADMIN_REPORTS,
        Action.VIEW_ORDER,
    }),
    Role.WAITER: frozenset({
        Action.WAITER_ORDERS,
        Action.CREATE_ORDER,
        Action.PAY_ORDER,
        Action.WAITER_REPORT,
        Action.VIEW_ORDER,
    }),
    Role.COOK: frozenset({
        Action.KITCHEN,
        Action.VIEW_ORDER,
    }),
}


def can(user: User | None, action: Action) -> bool:
    return (
        user is not None
        and user.status == EmployeeStatus.ACTIVE
        and action in ROLE_PERMISSIONS.get(user.role, frozenset())
    )


def require(conn: sqlite3.Connection, actor: User | None, action: Action) -> User:
    """Перечитывает пользователя из БД и проверяет право. Возвращает актуальный объект пользователя."""
    if actor is None:
        raise PermissionDenied("Требуется вход в систему.")
    user = UserRepository(conn).get(actor.id)
    if user is None or user.status != EmployeeStatus.ACTIVE:
        raise PermissionDenied("Учётная запись недоступна. Выйдите и войдите заново.")
    if not can(user, action):
        raise PermissionDenied("Недостаточно прав для этого действия.")
    return user
