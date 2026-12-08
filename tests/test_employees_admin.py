"""Редактирование карточки и увольнение сотрудников."""
from __future__ import annotations

from datetime import timedelta

import pytest

from cafe.models import EmployeeStatus, Role
from cafe.services.employee_service import EmployeeData
from cafe.services.errors import AuthenticationError, BusinessRuleError, PermissionDenied, ValidationError

from tests.conftest import NOW


def _edit_data(user, **overrides) -> EmployeeData:
    values = dict(
        last_name=user.last_name, first_name=user.first_name, middle_name=user.middle_name or "",
        no_middle_name=user.no_middle_name, birth_date=user.birth_date, phone=user.phone,
        address=user.address, role=user.role, hire_date=user.hire_date, login=user.login,
        password="", status=user.status, photo_file=None, contract_file=None,
    )
    values.update(overrides)
    return EmployeeData(**values)


def test_list_and_get(ctx, admin, staff):
    users = ctx.employees.list_employees(admin)
    assert len(users) == 1 + 4 + 3
    assert ctx.employees.get_employee(admin, staff.cooks[0].id).login == "cook1"


def test_non_admin_cannot_list(ctx, staff):
    with pytest.raises(PermissionDenied):
        ctx.employees.list_employees(staff.waiters[0])


def test_update_keeps_files_and_password(ctx, admin, staff):
    waiter = staff.waiters[0]
    updated = ctx.employees.update_employee(admin, waiter.id, _edit_data(waiter, phone="+7 999 000-00-00"))
    assert updated.phone == "+7 999 000-00-00"
    assert updated.photo_path == waiter.photo_path
    assert ctx.auth.login(waiter.login, "secret123").id == waiter.id


def test_update_replaces_photo_and_deletes_old(ctx, admin, staff, files):
    waiter = staff.waiters[0]
    old = ctx.storage.absolute(waiter.photo_path)
    updated = ctx.employees.update_employee(admin, waiter.id, _edit_data(waiter, photo_file=files.photo_png))
    assert updated.photo_path != waiter.photo_path
    assert ctx.storage.absolute(updated.photo_path).is_file()
    assert not old.exists()


def test_update_password(ctx, admin, staff):
    waiter = staff.waiters[0]
    ctx.employees.update_employee(admin, waiter.id, _edit_data(waiter, password="newpass1"))
    assert ctx.auth.login(waiter.login, "newpass1").id == waiter.id


def test_update_validation_still_applies(ctx, admin, staff):
    waiter = staff.waiters[0]
    with pytest.raises(ValidationError):
        ctx.employees.update_employee(admin, waiter.id, _edit_data(waiter, last_name=""))


def test_cannot_change_own_role(ctx, admin):
    with pytest.raises(ValidationError, match="собственную роль"):
        ctx.employees.update_employee(admin, admin.id, _edit_data(admin, role=Role.WAITER))


def test_cannot_change_role_while_in_shift(ctx, admin, staff, make_shift):
    make_shift()
    waiter = staff.waiters[0]
    with pytest.raises(ValidationError, match="смены"):
        ctx.employees.update_employee(admin, waiter.id, _edit_data(waiter, role=Role.COOK))


def test_change_role_when_not_in_shifts(ctx, admin, staff):
    waiter = staff.waiters[3]
    assert ctx.employees.update_employee(admin, waiter.id, _edit_data(waiter, role=Role.COOK)).role == Role.COOK


# ---------------------------------------------------------------- увольнение

def test_fire_employee(ctx, admin, staff):
    result = ctx.employees.fire_employee(admin, staff.waiters[3].id)
    assert result.user.status == EmployeeStatus.FIRED
    assert result.removed_from_shifts == [] and result.warnings == []
    with pytest.raises(AuthenticationError):
        ctx.auth.login("waiter4", "secret123")
    # запись не удаляется
    assert any(u.id == staff.waiters[3].id for u in ctx.employees.list_employees(admin))


def test_cannot_fire_self(ctx, admin):
    with pytest.raises(BusinessRuleError, match="самого себя"):
        ctx.employees.fire_employee(admin, admin.id)


def test_cannot_fire_twice(ctx, admin, staff):
    ctx.employees.fire_employee(admin, staff.cooks[0].id)
    with pytest.raises(BusinessRuleError, match="уже уволен"):
        ctx.employees.fire_employee(admin, staff.cooks[0].id)


def test_can_fire_other_admin_but_not_last(ctx, admin, make_data):
    second = ctx.employees.create_employee(admin, make_data(login="admin2", role=Role.ADMIN))
    ctx.employees.fire_employee(second, admin.id)  # второй админ увольняет первого
    with pytest.raises(BusinessRuleError):
        ctx.employees.fire_employee(second, second.id)


def test_fired_admin_loses_rights(ctx, admin, make_data, staff):
    second = ctx.employees.create_employee(admin, make_data(login="admin2", role=Role.ADMIN))
    ctx.employees.fire_employee(admin, second.id)
    with pytest.raises(PermissionDenied):
        ctx.employees.fire_employee(second, staff.cooks[0].id)


def test_fire_removes_from_future_shifts_only(ctx, admin, staff, make_shift, table_ids):
    active = make_shift()
    future = make_shift(day=NOW.date() + timedelta(days=2))
    waiter = staff.waiters[0]
    result = ctx.employees.fire_employee(admin, waiter.id)
    assert [s.id for s in result.removed_from_shifts] == [future.id]

    shifts = {s.id: s for s in ctx.shifts.list_shifts(admin)}
    assert waiter.id in {m.user_id for m in shifts[active.id].staff}
    assert waiter.id not in {m.user_id for m in shifts[future.id].staff}
    assert all(a.waiter_id != waiter.id for a in shifts[future.id].table_assignments)
    # в будущей смене осталось 3 человека -> предупреждение
    assert len(result.warnings) == 1
    assert "не меньше 4" in result.warnings[0]


def test_fire_last_cook_of_shift_warns(ctx, admin, staff, make_shift):
    make_shift(day=NOW.date() + timedelta(days=1), waiters=staff.waiters[:3], cooks=staff.cooks[:1])
    result = ctx.employees.fire_employee(admin, staff.cooks[0].id)
    assert "нет ни одного повара" in result.warnings[0]
