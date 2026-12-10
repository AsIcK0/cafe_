"""Настройки приложения: пути к папке данных и файлу БД."""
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
    db_path: str  # путь к файлу SQLite или ":memory:"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"


def load_settings() -> Settings:
    """Читает настройки из переменных окружения CAFE_DATA_DIR и CAFE_DB_PATH."""
    data_dir = Path(os.environ.get("CAFE_DATA_DIR") or PROJECT_ROOT / "data").resolve()
    db_path = os.environ.get("CAFE_DB_PATH") or str(data_dir / "cafe.db")
    return Settings(data_dir=data_dir, db_path=db_path)
