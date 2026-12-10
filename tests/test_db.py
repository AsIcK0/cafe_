"""Целостность БД: внешние ключи, ограничения, начальные данные, транзакции."""
from __future__ import annotations

from sqlite3 import IntegrityError

import pytest

from cafe.db import Database
from cafe.repositories import MenuRepository
from cafe.seed import MENU, TABLES, seed_reference_data


def _count(conn, table: str) -> int:
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_foreign_keys_enabled(ctx):
    with ctx.db.read() as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_seed_is_idempotent(ctx):
    with ctx.db.transaction() as conn:
        assert seed_reference_data(conn) == (0, 0)
        assert _count(conn, "menu_items") == len(MENU)
        assert _count(conn, "tables") == len(TABLES)


def test_menu_prices_in_kopecks(ctx):
    with ctx.db.read() as conn:
        assert MenuRepository(conn).get_by_name("Капучино").price_kop == 22000


def test_fk_violation_rejected(ctx):
    with pytest.raises(IntegrityError):
        with ctx.db.transaction() as conn:
            conn.execute("INSERT INTO shift_staff (shift_id, user_id) VALUES (999, 999)")


def test_assignment_requires_waiter_in_shift_staff(ctx, admin, make_data):
    waiter = ctx.employees.create_employee(admin, make_data(login="waiter1"))
    with ctx.db.transaction() as conn:
        shift_id = conn.execute(
            "INSERT INTO shifts (start_at, end_at, created_by_id, created_at) "
            "VALUES ('2026-12-08 09:00:00', '2026-12-08 21:00:00', ?, '2026-12-08 08:00:00')",
            (admin.id,),
        ).lastrowid
        table_id = conn.execute("SELECT id FROM tables LIMIT 1").fetchone()[0]
    with pytest.raises(IntegrityError):
        with ctx.db.transaction() as conn:
            conn.execute("INSERT INTO table_assignments (shift_id, table_id, waiter_id) VALUES (?, ?, ?)",
                         (shift_id, table_id, waiter.id))


def test_shift_end_after_start(ctx, admin):
    with pytest.raises(IntegrityError):
        with ctx.db.transaction() as conn:
            conn.execute(
                "INSERT INTO shifts (start_at, end_at, created_by_id, created_at) "
                "VALUES ('2026-12-08 21:00:00', '2026-12-08 09:00:00', ?, '2026-12-08 08:00:00')",
                (admin.id,),
            )


def test_paid_at_must_match_status(ctx, admin, staff, make_shift, table_ids, insert_order):
    order_id = insert_order(make_shift(), staff.waiters[0], table_ids[0])
    with pytest.raises(IntegrityError):
        with ctx.db.transaction() as conn:
            conn.execute("UPDATE orders SET status = 'paid' WHERE id = ?", (order_id,))


def test_login_unique_case_insensitive(ctx, admin):
    with pytest.raises(IntegrityError):
        with ctx.db.transaction() as conn:
            conn.execute(
                "INSERT INTO users (last_name, first_name, middle_name, no_middle_name, birth_date, phone, "
                "address, role, hire_date, login, password_hash, status, photo_path, contract_path, created_at) "
                "SELECT last_name, first_name, middle_name, no_middle_name, birth_date, phone, address, role, "
                "hire_date, 'ADMIN', password_hash, status, photo_path, contract_path, created_at FROM users"
            )


def test_transaction_rolls_back_on_error(ctx):
    with pytest.raises(RuntimeError):
        with ctx.db.transaction() as conn:
            conn.execute("INSERT INTO tables (number, seats) VALUES (99, 2)")
            raise RuntimeError("сбой")
    with ctx.db.read() as conn:
        assert conn.execute("SELECT count(*) FROM tables WHERE number = 99").fetchone()[0] == 0


def test_database_file_created(tmp_path):
    path = tmp_path / "sub" / "cafe.db"
    db = Database(str(path))
    db.create_schema()
    db.close()
    assert path.is_file()
