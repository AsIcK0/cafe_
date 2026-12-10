from __future__ import annotations

from datetime import date, datetime, time
from pathlib import Path
from types import SimpleNamespace

import pytest

from cafe.bootstrap import AppContext, build_context
from cafe.config import Settings
from cafe.db import dt_to_db
from cafe.models import EmployeeStatus, OrderStatus, Role, Shift
from cafe.repositories import MenuRepository, OrderRepository, TableRepository
from cafe.services import auth_service
from cafe.services.clock import FixedClock
from cafe.services.employee_service import EmployeeData
from cafe.services.shift_service import ShiftData, build_shift_times

NOW = datetime(2026, 12, 8, 12, 0)

JPG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF_BYTES = b"%PDF-1.4\n%test\n"


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    monkeypatch.setattr(auth_service, "PBKDF2_ITERATIONS", 1000)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def ctx(tmp_path: Path, clock: FixedClock):
    context = build_context(Settings(data_dir=tmp_path / "data", db_path=":memory:"), clock=clock)
    yield context
    context.close()


@pytest.fixture
def files(tmp_path: Path) -> SimpleNamespace:
    src = tmp_path / "src"
    src.mkdir()
    photo = src / "photo.jpg"
    photo.write_bytes(JPG_BYTES)
    photo_png = src / "photo.png"
    photo_png.write_bytes(PNG_BYTES)
    contract = src / "contract.pdf"
    contract.write_bytes(PDF_BYTES)
    return SimpleNamespace(dir=src, photo=photo, photo_png=photo_png, contract=contract)


@pytest.fixture
def make_data(files):
    counter = iter(range(1, 1000))

    def make(**overrides) -> EmployeeData:
        n = next(counter)
        values = dict(
            last_name="Иванов",
            first_name="Иван",
            middle_name="Иванович",
            no_middle_name=False,
            birth_date=date(1990, 5, 17),
            phone="+7 900 123-45-67",
            address="г. Москва, ул. Ленина, д. 1",
            role=Role.WAITER,
            hire_date=date(2024, 1, 10),
            login=f"user{n}",
            password="secret123",
            status=EmployeeStatus.ACTIVE,
            photo_file=files.photo,
            contract_file=files.contract,
        )
        values.update(overrides)
        return EmployeeData(**values)

    return make


@pytest.fixture
def admin(ctx: AppContext, make_data):
    return ctx.employees.create_first_admin(make_data(login="admin", password="admin123"))


@pytest.fixture
def staff(ctx: AppContext, admin, make_data) -> SimpleNamespace:
    """4 официанта и 3 повара."""
    waiters = [
        ctx.employees.create_employee(admin, make_data(login=f"waiter{i}", last_name=f"Официантов{i}", role=Role.WAITER))
        for i in range(1, 5)
    ]
    cooks = [
        ctx.employees.create_employee(admin, make_data(login=f"cook{i}", last_name=f"Поваров{i}", role=Role.COOK))
        for i in range(1, 4)
    ]
    return SimpleNamespace(waiters=waiters, cooks=cooks)


@pytest.fixture
def table_ids(ctx: AppContext) -> list[int]:
    with ctx.db.read() as conn:
        return [t.id for t in TableRepository(conn).list_all()]


@pytest.fixture
def menu_ids(ctx: AppContext) -> list[int]:
    with ctx.db.read() as conn:
        return sorted(m.id for m in MenuRepository(conn).list_active())


@pytest.fixture
def make_shift(ctx: AppContext, admin, staff, table_ids):
    """Создаёт смену через сервис: по умолчанию сегодня 09:00–21:00 (активна в NOW),
    2 официанта + 2 повара, столики 1–2 у первого официанта, 3–4 у второго."""

    def make(day: date | None = None, start: time = time(9), end: time = time(21),
             waiters=None, cooks=None, assignments=None) -> Shift:
        waiters = staff.waiters[:2] if waiters is None else waiters
        cooks = staff.cooks[:2] if cooks is None else cooks
        if assignments is None:
            assignments = {}
            for i, w in enumerate(waiters[:2]):
                assignments[table_ids[2 * i]] = w.id
                assignments[table_ids[2 * i + 1]] = w.id
        start_at, end_at = build_shift_times(day or NOW.date(), start, end)
        return ctx.shifts.create_shift(
            admin, ShiftData(start_at, end_at, [u.id for u in [*waiters, *cooks]], assignments)
        )

    return make


@pytest.fixture
def insert_order(ctx: AppContext, menu_ids):
    """Вставляет заказ напрямую в БД в нужном статусе (минуя правила переходов)."""

    def insert(shift: Shift, waiter, table_id: int, status: OrderStatus = OrderStatus.ACCEPTED,
               items: dict[int, int] | None = None) -> int:
        items = items or {menu_ids[0]: 2, menu_ids[1]: 1}
        with ctx.db.transaction() as conn:
            repo = OrderRepository(conn)
            order_id = repo.add(shift_id=shift.id, waiter_id=waiter.id, table_id=table_id, guests_count=2,
                                status=OrderStatus.ACCEPTED, created_at=ctx.clock.now())
            menu = MenuRepository(conn)
            for menu_id, qty in items.items():
                repo.add_item(order_id, menu_id, qty, menu.get(menu_id).price_kop)
            paid_at = dt_to_db(ctx.clock.now()) if status == OrderStatus.PAID else None
            conn.execute("UPDATE orders SET status = ?, paid_at = ? WHERE id = ?", (status.value, paid_at, order_id))
            return order_id

    return insert
