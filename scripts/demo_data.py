"""Заполняет БД демонстрационными данными.

Создаёт сотрудников всех ролей, вчерашнюю (завершённую), активную и завтрашнюю смены,
заказы во всех статусах, включая оплаченные с ПКО (наличный и безналичный расчёт). Все данные создаются через сервисы приложения, поэтому
проходят те же проверки, что и при работе через интерфейс.

Запуск:
    python scripts/demo_data.py           — только если в БД ещё нет сотрудников
    python scripts/demo_data.py --reset   — удалить текущую БД SQLite и файлы и создать заново
"""
from __future__ import annotations

import argparse
import shutil
import struct
import sys
import tempfile
import zlib
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cafe.bootstrap import AppContext, build_context  # noqa: E402
from cafe.config import load_settings  # noqa: E402
from cafe.models import MenuItem, OrderStatus, PaymentMethod, Role, User  # noqa: E402
from cafe.services.clock import FixedClock  # noqa: E402
from cafe.services.employee_service import EmployeeData  # noqa: E402
from cafe.services.order_service import OrderData, OrderLine  # noqa: E402
from cafe.services.shift_service import ShiftData  # noqa: E402

# (логин, пароль, роль, фамилия, имя, отчество или None, цвет фото)
EMPLOYEES = [
    ("admin", "admin123", Role.ADMIN, "Орлова", "Елена", "Викторовна", (90, 110, 160)),
    ("waiter1", "waiter123", Role.WAITER, "Смирнов", "Алексей", "Игоревич", (70, 140, 120)),
    ("waiter2", "waiter123", Role.WAITER, "Кузнецова", "Дарья", "Сергеевна", (160, 100, 120)),
    ("waiter3", "waiter123", Role.WAITER, "Ким", "Виктор", None, (120, 120, 60)),
    ("cook1", "cook123", Role.COOK, "Волков", "Андрей", "Павлович", (180, 120, 60)),
    ("cook2", "cook123", Role.COOK, "Лебедева", "Ольга", "Николаевна", (130, 80, 160)),
    ("cook3", "cook123", Role.COOK, "Морозов", "Илья", "Андреевич", (60, 100, 170)),
]


def png_bytes(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    """Однотонная PNG-картинка без сторонних библиотек."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    row = b"\x00" + bytes(rgb) * width
    raw = row * height
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


def pdf_bytes(title: str) -> bytes:
    """Минимальный одностраничный PDF (латиница — шрифт не нужен)."""
    content = f"BT /F1 18 Tf 72 760 Td ({title}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def reset(ctx_settings) -> None:
    url = ctx_settings.database_url
    if not url.startswith("sqlite:///"):
        raise SystemExit("--reset поддерживается только для SQLite. Очистите БД вручную.")
    db_file = Path(url.removeprefix("sqlite:///"))
    db_file.unlink(missing_ok=True)
    shutil.rmtree(ctx_settings.data_dir / "files", ignore_errors=True)
    print(f"Удалены {db_file} и папка files.")


def create_employees(ctx: AppContext, workdir: Path) -> dict[str, User]:
    users: dict[str, User] = {}
    admin: User | None = None
    for i, (login, password, role, last, first, middle, color) in enumerate(EMPLOYEES):
        photo = workdir / f"{login}.png"
        photo.write_bytes(png_bytes(240, 300, color))
        contract = workdir / f"{login}_contract.pdf"
        contract.write_bytes(pdf_bytes(f"Employment contract (demo): {login}"))
        data = EmployeeData(
            last_name=last, first_name=first, middle_name=middle or "", no_middle_name=middle is None,
            birth_date=date(1985 + i * 2, 1 + i, 10 + i), phone=f"+7 900 555-0{i}-{10 + i}",
            address=f"г. Москва, ул. Тверская, д. {i + 3}, кв. {10 * i + 5}",
            role=role, hire_date=date(2023, 1 + i, 15), login=login, password=password,
            photo_file=photo, contract_file=contract,
        )
        if admin is None:
            admin = ctx.employees.create_first_admin(data)
            users[login] = admin
        else:
            users[login] = ctx.employees.create_employee(admin, data)
    return users


def make_shift(ctx: AppContext, admin: User, start_at: datetime, hours: int,
               staff: list[User], tables: dict[int, User]) -> int:
    ids = _table_ids(ctx)
    data = ShiftData(start_at, start_at + timedelta(hours=hours), [u.id for u in staff],
                     {ids[number]: waiter.id for number, waiter in tables.items()})
    return ctx.shifts.create_shift(admin, data).id


def _table_ids(ctx: AppContext) -> dict[int, int]:
    from cafe.models import CafeTable
    with ctx.session_factory() as s:
        return {t.number: t.id for t in s.query(CafeTable)}


def _menu(ctx: AppContext) -> dict[str, int]:
    with ctx.session_factory() as s:
        return {m.name: m.id for m in s.query(MenuItem)}


def place_order(ctx: AppContext, clock: FixedClock, at: datetime, waiter: User, table_number: int,
                guests: int, items: dict[str, int], cook: User, target: OrderStatus,
                method: PaymentMethod | None = None) -> int:
    """Официант создаёт заказ в момент at, повар доводит его до нужного статуса,
    при target=PAID официант принимает оплату (формируется ПКО)."""
    menu = _menu(ctx)
    clock.set(at)
    order = ctx.orders.create_order(waiter, OrderData(
        _table_ids(ctx)[table_number], guests, [OrderLine(menu[name], qty) for name, qty in items.items()]
    ))
    for step, status in enumerate((OrderStatus.COOKING, OrderStatus.READY), start=1):
        if list(OrderStatus).index(target) < list(OrderStatus).index(status):
            break
        clock.set(at + timedelta(minutes=5 * step))
        ctx.orders.change_status(cook, order.id, status)
    if target == OrderStatus.PAID:
        clock.set(at + timedelta(minutes=25))
        ctx.payments.pay_order(waiter, order.id, method or PaymentMethod.CASH)
    return order.id


def main() -> int:
    parser = argparse.ArgumentParser(description="Демо-данные ИС «Кафе»")
    parser.add_argument("--reset", action="store_true", help="удалить текущую БД SQLite и файлы перед загрузкой")
    args = parser.parse_args()

    settings = load_settings()
    if args.reset:
        reset(settings)

    real_now = datetime.now().replace(second=0, microsecond=0)
    # активная смена: началась 2–3 часа назад, длится 12 часов
    active_start = real_now.replace(minute=0) - timedelta(hours=2)
    past_start = datetime.combine(active_start.date() - timedelta(days=1), time(10))
    future_start = datetime.combine(active_start.date() + timedelta(days=2), time(10))

    clock = FixedClock(past_start - timedelta(hours=1))
    ctx = build_context(settings, clock=clock)
    try:
        if not ctx.auth.needs_first_admin():
            print("В БД уже есть сотрудники. Чтобы загрузить демо-данные заново, запустите с ключом --reset.")
            return 1
        with tempfile.TemporaryDirectory() as tmp:
            u = create_employees(ctx, Path(tmp))
        admin = u["admin"]
        w1, w2, w3 = u["waiter1"], u["waiter2"], u["waiter3"]
        c1, c2, c3 = u["cook1"], u["cook2"], u["cook3"]

        # ---- вчерашняя смена (создаётся «вчера», чтобы пройти правило горизонта)
        make_shift(ctx, admin, past_start, 12, [w1, w2, c1, c2], {1: w1, 2: w1, 3: w1, 4: w2, 5: w2, 6: w2})
        t = past_start + timedelta(hours=2)
        place_order(ctx, clock, t, w1, 1, 2, {"Борщ со сметаной": 2, "Чай чёрный": 2}, c1, OrderStatus.READY)
        place_order(ctx, clock, t + timedelta(hours=1), w2, 4, 3,
                    {"Стейк из говядины": 1, "Паста карбонара": 2, "Морс клюквенный": 3}, c2,
                    OrderStatus.PAID, PaymentMethod.CARD)
        place_order(ctx, clock, t + timedelta(hours=3), w1, 2, 2,
                    {"Салат «Оливье»": 2, "Бефстроганов с картофельным пюре": 2}, c1,
                    OrderStatus.PAID, PaymentMethod.CASH)

        # ---- активная смена
        clock.set(active_start)
        make_shift(ctx, admin, active_start, 12, [w1, w2, w3, c1, c2],
                   {1: w1, 2: w1, 3: w1, 4: w2, 5: w2, 6: w2, 7: w3, 8: w3, 9: w3})
        t = active_start + timedelta(minutes=15)
        place_order(ctx, clock, active_start + timedelta(minutes=2), w2, 6, 2,
                    {"Капучино": 2, "Чизкейк": 2}, c2, OrderStatus.PAID, PaymentMethod.CASH)
        place_order(ctx, clock, active_start + timedelta(minutes=5), w3, 8, 3,
                    {"Паста карбонара": 3, "Лимонад домашний": 3}, c1, OrderStatus.PAID, PaymentMethod.CARD)
        place_order(ctx, clock, t, w1, 1, 2, {"Салат «Цезарь» с курицей": 2, "Капучино": 2}, c1,
                    OrderStatus.READY)
        place_order(ctx, clock, t + timedelta(minutes=20), w2, 4, 4,
                    {"Солянка мясная": 2, "Бефстроганов с картофельным пюре": 2, "Лимонад домашний": 4},
                    c2, OrderStatus.COOKING)
        place_order(ctx, clock, t + timedelta(minutes=40), w3, 7, 6,
                    {"Куриное филе гриль с овощами": 3, "Салат «Греческий»": 3, "Морс клюквенный": 6},
                    c1, OrderStatus.READY)
        place_order(ctx, clock, t + timedelta(minutes=60), w1, 2, 1, {"Тирамису": 1, "Чай чёрный": 1}, c1,
                    OrderStatus.ACCEPTED)
        place_order(ctx, clock, t + timedelta(minutes=80), w2, 5, 2,
                    {"Крем-суп грибной": 2, "Чизкейк": 2}, c2, OrderStatus.ACCEPTED)

        # ---- запланированная смена послезавтра
        clock.set(real_now)
        make_shift(ctx, admin, future_start, 12, [w2, w3, c2, c3], {1: w2, 2: w2, 3: w3, 4: w3})
    finally:
        ctx.close()

    print("Демо-данные загружены.")
    print(f"БД: {settings.database_url}")
    print("Учётные записи (логин / пароль):")
    for login, password, role, last, first, *_ in EMPLOYEES:
        print(f"  {role.label:<14} {last + ' ' + first:<18} {login} / {password}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
