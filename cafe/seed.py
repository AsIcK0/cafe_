"""Начальные (справочные) данные: меню и столики. Повторный запуск ничего не дублирует."""
from __future__ import annotations

from sqlalchemy.orm import Session

from cafe.models import CafeTable, MenuItem
from cafe.repositories import MenuRepository, TableRepository

# (категория, название, цена в рублях)
MENU: list[tuple[str, str, int]] = [
    ("Салаты", "Салат «Цезарь» с курицей", 450),
    ("Салаты", "Салат «Греческий»", 380),
    ("Салаты", "Салат «Оливье»", 320),
    ("Супы", "Борщ со сметаной", 350),
    ("Супы", "Солянка мясная", 390),
    ("Супы", "Крем-суп грибной", 340),
    ("Горячее", "Стейк из говядины", 1250),
    ("Горячее", "Куриное филе гриль с овощами", 590),
    ("Горячее", "Паста карбонара", 520),
    ("Горячее", "Бефстроганов с картофельным пюре", 640),
    ("Десерты", "Чизкейк", 360),
    ("Десерты", "Тирамису", 390),
    ("Десерты", "Блины со сгущёнкой", 250),
    ("Напитки", "Чай чёрный", 150),
    ("Напитки", "Капучино", 220),
    ("Напитки", "Морс клюквенный", 180),
    ("Напитки", "Лимонад домашний", 250),
]

# (номер столика, число мест)
TABLES: list[tuple[int, int]] = [
    (1, 2), (2, 2), (3, 4), (4, 4), (5, 4), (6, 4), (7, 6), (8, 6), (9, 8), (10, 2),
]


def seed_reference_data(session: Session) -> tuple[int, int]:
    """Добавляет недостающие позиции меню и столики. Возвращает (добавлено блюд, добавлено столиков)."""
    menu_repo = MenuRepository(session)
    table_repo = TableRepository(session)
    added_menu = added_tables = 0
    for category, name, price_rub in MENU:
        if menu_repo.get_by_name(name) is None:
            menu_repo.add(MenuItem(name=name, category=category, price_kop=price_rub * 100, is_active=True))
            added_menu += 1
    for number, seats in TABLES:
        if table_repo.get_by_number(number) is None:
            table_repo.add(CafeTable(number=number, seats=seats))
            added_tables += 1
    session.flush()
    return added_menu, added_tables
