"""Целостность БД: внешние ключи, ограничения, начальные данные."""
from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from cafe.models import CafeTable, MenuItem, Shift, ShiftStaff, TableAssignment
from cafe.seed import MENU, TABLES, seed_reference_data


def test_foreign_keys_enabled(ctx):
    with ctx.session_factory() as s:
        assert s.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_seed_is_idempotent(ctx):
    with ctx.session_factory.begin() as s:
        assert seed_reference_data(s) == (0, 0)
        assert s.scalar(select(func.count()).select_from(MenuItem)) == len(MENU)
        assert s.scalar(select(func.count()).select_from(CafeTable)) == len(TABLES)


def test_menu_prices_in_kopecks(ctx):
    with ctx.session_factory() as s:
        item = s.scalars(select(MenuItem).where(MenuItem.name == "Капучино")).one()
        assert item.price_kop == 22000


def test_fk_violation_rejected(ctx):
    with pytest.raises(IntegrityError):
        with ctx.session_factory.begin() as s:
            s.add(ShiftStaff(shift_id=999, user_id=999))


def test_assignment_requires_waiter_in_shift_staff(ctx, admin, make_data):
    waiter = ctx.employees.create_employee(admin, make_data(login="waiter1"))
    with ctx.session_factory.begin() as s:
        shift = Shift(
            start_at=datetime(2026, 12, 8, 9), end_at=datetime(2026, 12, 8, 21),
            created_by_id=admin.id, created_at=datetime(2026, 12, 8, 8),
        )
        s.add(shift)
        s.flush()
        shift_id = shift.id
        table_id = s.scalars(select(CafeTable.id)).first()
    with pytest.raises(IntegrityError):
        with ctx.session_factory.begin() as s:
            s.add(TableAssignment(shift_id=shift_id, table_id=table_id, waiter_id=waiter.id))


def test_shift_end_after_start(ctx, admin):
    with pytest.raises(IntegrityError):
        with ctx.session_factory.begin() as s:
            s.add(Shift(
                start_at=datetime(2026, 12, 8, 21), end_at=datetime(2026, 12, 8, 9),
                created_by_id=admin.id, created_at=datetime(2026, 12, 8, 8),
            ))
