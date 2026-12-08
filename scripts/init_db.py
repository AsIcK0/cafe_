"""Создаёт таблицы БД и заполняет меню и столики.

Запуск:  python scripts/init_db.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cafe.config import load_settings  # noqa: E402
from cafe.db import create_db_engine, create_schema, create_session_factory  # noqa: E402
from cafe.seed import seed_reference_data  # noqa: E402


def main() -> int:
    settings = load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = create_db_engine(settings.database_url)
    create_schema(engine)
    with create_session_factory(engine).begin() as session:
        added_menu, added_tables = seed_reference_data(session)
    engine.dispose()
    print(f"БД: {settings.database_url}")
    print(f"Добавлено позиций меню: {added_menu}, столиков: {added_tables}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
