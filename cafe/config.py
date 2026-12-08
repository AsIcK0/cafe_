"""Настройки приложения: пути и строка подключения к БД."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    database_url: str

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"


def load_settings() -> Settings:
    """Читает настройки из переменных окружения CAFE_DATA_DIR и CAFE_DB_URL.

    Для перехода на PostgreSQL достаточно задать, например,
    CAFE_DB_URL=postgresql+psycopg://user:pass@localhost/cafe
    """
    data_dir = Path(os.environ.get("CAFE_DATA_DIR") or PROJECT_ROOT / "data").resolve()
    url = os.environ.get("CAFE_DB_URL") or f"sqlite:///{(data_dir / 'cafe.db').as_posix()}"
    return Settings(data_dir=data_dir, database_url=url)
