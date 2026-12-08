"""Форматирование денег, дат и текста для интерфейса и отчётов."""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cafe.models import Order, Shift


def format_money(kop: int) -> str:
    sign = "-" if kop < 0 else ""
    rub, k = divmod(abs(kop), 100)
    return f"{sign}{rub:,}".replace(",", " ") + f",{k:02d} ₽"


def format_dt(value: datetime | None) -> str:
    return value.strftime("%d.%m.%Y %H:%M") if value else ""


def plural(n: int, one: str, few: str, many: str) -> str:
    """plural(3, "сотрудник", "сотрудника", "сотрудников") -> "3 сотрудника"."""
    n_abs = abs(n)
    if n_abs % 10 == 1 and n_abs % 100 != 11:
        word = one
    elif 2 <= n_abs % 10 <= 4 and not 12 <= n_abs % 100 <= 14:
        word = few
    else:
        word = many
    return f"{n} {word}"


def shift_label(shift: Shift) -> str:
    """08.12.2026 09:00–21:00 или 08.12.2026 20:00–09.12 04:00 при переходе через полночь."""
    start, end = shift.start_at, shift.end_at
    if end.date() == start.date():
        return f"{start:%d.%m.%Y %H:%M}–{end:%H:%M}"
    return f"{start:%d.%m.%Y %H:%M}–{end:%d.%m %H:%M}"


def table_label(table) -> str:
    """Столик № 3 (4 места)."""
    return f"Столик № {table.number} ({plural(table.seats, 'место', 'места', 'мест')})"


def order_number(order: Order | int) -> str:
    order_id = order if isinstance(order, int) else order.id
    return f"№ {order_id}"


def order_composition(order: Order) -> str:
    return ", ".join(f"{item.menu_item.name} × {item.quantity}" for item in order.items)
