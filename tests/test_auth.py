"""Авторизация и создание первого администратора."""
from __future__ import annotations

import pytest
from sqlalchemy import update

from cafe.models import EmployeeStatus, Role, User
from cafe.services.errors import AuthenticationError, PermissionDenied


def test_empty_db_needs_first_admin(ctx):
    assert ctx.auth.needs_first_admin() is True


def test_first_admin_created_with_forced_role(ctx, make_data):
    user = ctx.employees.create_first_admin(make_data(role=Role.COOK, status=EmployeeStatus.FIRED))
    assert user.role == Role.ADMIN
    assert user.status == EmployeeStatus.ACTIVE
    assert ctx.auth.needs_first_admin() is False


def test_second_first_admin_rejected(ctx, admin, make_data):
    with pytest.raises(PermissionDenied):
        ctx.employees.create_first_admin(make_data(login="other"))


def test_password_stored_as_bcrypt_hash(ctx, admin):
    assert admin.password_hash != "admin123"
    assert admin.password_hash.startswith("$2")


def test_login_success(ctx, admin):
    user = ctx.auth.login("admin", "admin123")
    assert user.id == admin.id
    assert user.role == Role.ADMIN


def test_login_is_case_insensitive_for_login(ctx, admin):
    assert ctx.auth.login("  ADMIN ", "admin123").id == admin.id


@pytest.mark.parametrize(
    ("login", "password"),
    [("admin", "wrong"), ("nobody", "admin123"), ("", "admin123"), ("admin", "")],
)
def test_login_fails(ctx, admin, login, password):
    with pytest.raises(AuthenticationError):
        ctx.auth.login(login, password)


def test_fired_employee_cannot_login(ctx, admin, make_data):
    waiter = ctx.employees.create_employee(admin, make_data(login="waiter", password="waiter123"))
    with ctx.session_factory.begin() as s:
        s.execute(update(User).where(User.id == waiter.id).values(status=EmployeeStatus.FIRED))
    with pytest.raises(AuthenticationError, match="уволен"):
        ctx.auth.login("waiter", "waiter123")


def test_wrong_password_of_fired_employee_does_not_reveal_status(ctx, admin, make_data):
    waiter = ctx.employees.create_employee(admin, make_data(login="waiter", password="waiter123"))
    with ctx.session_factory.begin() as s:
        s.execute(update(User).where(User.id == waiter.id).values(status=EmployeeStatus.FIRED))
    with pytest.raises(AuthenticationError, match="Неверный"):
        ctx.auth.login("waiter", "bad-password")
