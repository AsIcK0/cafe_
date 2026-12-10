"""Авторизация и создание первого администратора."""
from __future__ import annotations

import pytest
from cafe.models import EmployeeStatus, Role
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


def test_password_stored_as_pbkdf2_hash(ctx, admin):
    assert "admin123" not in admin.password_hash
    algorithm, iterations, salt, key = admin.password_hash.split("$")
    assert algorithm == "pbkdf2_sha256" and int(iterations) > 0
    assert len(bytes.fromhex(salt)) == 16 and len(bytes.fromhex(key)) == 32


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
    with ctx.db.transaction() as conn:
        conn.execute("UPDATE users SET status = ? WHERE id = ?", (EmployeeStatus.FIRED.value, waiter.id))
    with pytest.raises(AuthenticationError, match="уволен"):
        ctx.auth.login("waiter", "waiter123")


def test_wrong_password_of_fired_employee_does_not_reveal_status(ctx, admin, make_data):
    waiter = ctx.employees.create_employee(admin, make_data(login="waiter", password="waiter123"))
    with ctx.db.transaction() as conn:
        conn.execute("UPDATE users SET status = ? WHERE id = ?", (EmployeeStatus.FIRED.value, waiter.id))
    with pytest.raises(AuthenticationError, match="Неверный"):
        ctx.auth.login("waiter", "bad-password")


def test_pbkdf2_matches_reference_vector():
    """PBKDF2-HMAC-SHA256 (hashlib) совпадает с эталоном RFC 7914 (раздел 11)."""
    from cafe.services.auth_service import _derive

    key = _derive("passwd", b"salt", 1)
    assert key.hex() == "55ac046e56e3089fec1691c22544b605f94185216dde0465e68b9d57c20dacbc"


def test_same_password_different_salt(ctx):
    from cafe.services.auth_service import hash_password, verify_password

    a, b = hash_password("secret123"), hash_password("secret123")
    assert a != b
    assert verify_password("secret123", a) and verify_password("secret123", b)
    assert not verify_password("secret124", a)
    assert not verify_password("secret123", "мусор")
