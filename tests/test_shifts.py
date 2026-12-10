"""Смены: горизонт 5 дней, состав, пересечения, переход через полночь, закрепление столиков."""
from __future__ import annotations

from datetime import datetime, time, timedelta

import pytest
from sqlite3 import IntegrityError

from cafe.services.errors import BusinessRuleError, PermissionDenied, ValidationError
from cafe.services.shift_service import ShiftData, ShiftState, build_shift_times

from tests.conftest import NOW

TODAY = NOW.date()


# ---------------------------------------------------------------- горизонт 5 дней

@pytest.mark.parametrize("days", [0, 1, 5])
def test_shift_within_horizon(make_shift, days):
    shift = make_shift(day=TODAY + timedelta(days=days))
    assert shift.start_at.date() == TODAY + timedelta(days=days)


@pytest.mark.parametrize("days", [-1, 6, 30])
def test_shift_outside_horizon_rejected(make_shift, days):
    with pytest.raises(ValidationError) as info:
        make_shift(day=TODAY + timedelta(days=days))
    assert "date" in info.value.field_errors


# ---------------------------------------------------------------- состав

def test_minimum_four_staff(make_shift, staff):
    make_shift(waiters=staff.waiters[:2], cooks=staff.cooks[:2])


def test_maximum_seven_staff(make_shift, staff):
    make_shift(waiters=staff.waiters[:4], cooks=staff.cooks[:3])


def test_three_staff_rejected(make_shift, staff):
    with pytest.raises(ValidationError, match="не меньше 4"):
        make_shift(waiters=staff.waiters[:2], cooks=staff.cooks[:1])


def test_eight_staff_rejected(ctx, make_shift, staff, make_data, admin):
    from cafe.models import Role
    extra = ctx.employees.create_employee(admin, make_data(login="cook99", role=Role.COOK))
    with pytest.raises(ValidationError, match="не больше 7"):
        make_shift(waiters=staff.waiters[:4], cooks=[*staff.cooks[:3], extra])


def test_shift_without_cook_rejected(make_shift, staff):
    with pytest.raises(ValidationError, match="нет ни одного повара"):
        make_shift(waiters=staff.waiters[:4], cooks=[])


def test_shift_without_waiter_rejected(make_shift, staff):
    with pytest.raises(ValidationError, match="нет ни одного официанта"):
        make_shift(waiters=[], cooks=staff.cooks[:3], assignments={})


def test_admin_cannot_be_in_staff(make_shift, staff, admin):
    with pytest.raises(ValidationError, match="только официанты и повара"):
        make_shift(waiters=staff.waiters[:2], cooks=[*staff.cooks[:2], admin])


def test_fired_employee_cannot_be_assigned(ctx, make_shift, staff, admin):
    ctx.employees.fire_employee(admin, staff.cooks[2].id)
    with pytest.raises(ValidationError, match="уволен"):
        make_shift(cooks=staff.cooks[1:3])


def test_only_admin_manages_shifts(ctx, staff):
    start, end = build_shift_times(TODAY, time(9), time(21))
    with pytest.raises(PermissionDenied):
        ctx.shifts.create_shift(staff.waiters[0], ShiftData(start, end, [], {}))


# ---------------------------------------------------------------- время

def test_overlapping_shifts_rejected(make_shift):
    make_shift(start=time(9), end=time(15))
    with pytest.raises(ValidationError, match="пересекается"):
        make_shift(start=time(14), end=time(20))


def test_adjacent_shifts_allowed(make_shift):
    make_shift(start=time(9), end=time(15))
    make_shift(start=time(15), end=time(23))


def test_overnight_shift_and_active_detection(ctx, clock, make_shift):
    shift = make_shift(day=TODAY + timedelta(days=1), start=time(20), end=time(4))
    assert shift.end_at == datetime.combine(TODAY + timedelta(days=2), time(4))
    clock.set(datetime.combine(TODAY + timedelta(days=2), time(2, 30)))
    active = ctx.shifts.get_active_shift()
    assert active is not None and active.id == shift.id
    assert ctx.shifts.state(shift) == ShiftState.ACTIVE
    clock.set(datetime.combine(TODAY + timedelta(days=2), time(4)))
    assert ctx.shifts.get_active_shift() is None
    assert ctx.shifts.state(shift) == ShiftState.FINISHED


def test_overnight_overlap_detected(make_shift):
    make_shift(day=TODAY + timedelta(days=1), start=time(20), end=time(4))
    with pytest.raises(ValidationError, match="пересекается"):
        make_shift(day=TODAY + timedelta(days=2), start=time(3), end=time(10))


def test_end_equal_start_means_next_day_but_over_24h_impossible():
    start, end = build_shift_times(TODAY, time(9), time(9))
    assert end - start == timedelta(hours=24)


def test_active_shift_now(ctx, make_shift):
    shift = make_shift()
    assert ctx.shifts.get_active_shift().id == shift.id


# ---------------------------------------------------------------- столики

def test_table_assigned_only_to_waiter_of_shift(make_shift, staff, table_ids):
    with pytest.raises(ValidationError, match="только за официантом"):
        make_shift(assignments={table_ids[0]: staff.waiters[3].id})


def test_table_cannot_be_assigned_to_cook(make_shift, staff, table_ids):
    with pytest.raises(ValidationError, match="только за официантом"):
        make_shift(assignments={table_ids[0]: staff.cooks[0].id})


def test_one_table_one_waiter_in_db(ctx, make_shift, staff, table_ids):
    shift = make_shift()
    with pytest.raises(IntegrityError):
        with ctx.db.transaction() as conn:
            conn.execute("INSERT INTO table_assignments (shift_id, table_id, waiter_id) VALUES (?, ?, ?)",
                         (shift.id, table_ids[0], staff.waiters[1].id))


def test_assignments_saved(make_shift, staff, table_ids):
    shift = make_shift()
    saved = {a.table_id: a.waiter_id for a in shift.table_assignments}
    assert saved == {table_ids[0]: staff.waiters[0].id, table_ids[1]: staff.waiters[0].id,
                     table_ids[2]: staff.waiters[1].id, table_ids[3]: staff.waiters[1].id}


# ---------------------------------------------------------------- изменение и удаление

def test_update_shift_reassigns_tables(ctx, admin, make_shift, staff, table_ids):
    shift = make_shift(day=TODAY + timedelta(days=1))
    ids = [u.id for u in (*staff.waiters[:3], *staff.cooks[:2])]
    data = ShiftData(shift.start_at, shift.end_at, ids,
                     {table_ids[0]: staff.waiters[2].id, table_ids[1]: staff.waiters[0].id})
    updated = ctx.shifts.update_shift(admin, shift.id, data)
    assert {m.user_id for m in updated.staff} == set(ids)
    assert {a.table_id: a.waiter_id for a in updated.table_assignments} == data.assignments


def test_cannot_remove_waiter_with_orders(ctx, admin, make_shift, staff, table_ids, insert_order):
    shift = make_shift()
    insert_order(shift, staff.waiters[0], table_ids[0])
    ids = [u.id for u in (staff.waiters[1], staff.waiters[2], *staff.cooks[:2])]
    with pytest.raises(ValidationError, match="есть заказы"):
        ctx.shifts.update_shift(admin, shift.id, ShiftData(shift.start_at, shift.end_at, ids, {}))


def test_finished_shift_not_editable(ctx, clock, admin, make_shift):
    shift = make_shift()
    clock.set(NOW + timedelta(days=1))
    data = ShiftData(shift.start_at, shift.end_at, [m.user_id for m in shift.staff], {})
    with pytest.raises(BusinessRuleError, match="Завершённую"):
        ctx.shifts.update_shift(admin, shift.id, data)


def test_delete_future_shift(ctx, admin, make_shift):
    shift = make_shift(day=TODAY + timedelta(days=2))
    ctx.shifts.delete_shift(admin, shift.id)
    assert all(s.id != shift.id for s in ctx.shifts.list_shifts(admin))


def test_active_shift_cannot_be_deleted(ctx, admin, make_shift):
    shift = make_shift()
    with pytest.raises(BusinessRuleError):
        ctx.shifts.delete_shift(admin, shift.id)
