"""Подключение TTF-шрифта с кириллицей для PDF."""
from __future__ import annotations

from reportlab.lib.fonts import addMapping
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from cafe.config import FONTS_DIR
from cafe.services.errors import ServiceError

FONT = "DejaVuSans"
FONT_BOLD = "DejaVuSans-Bold"
_FILES = {FONT: "DejaVuSans.ttf", FONT_BOLD: "DejaVuSans-Bold.ttf"}
_registered = False


def register_fonts() -> None:
    global _registered
    if _registered:
        return
    for name, filename in _FILES.items():
        path = FONTS_DIR / filename
        if not path.is_file():
            raise ServiceError(
                f"Не найден шрифт {filename} в папке {FONTS_DIR}. Без него PDF не будет отображать кириллицу."
            )
        pdfmetrics.registerFont(TTFont(name, str(path)))
    addMapping(FONT, 0, 0, FONT)
    addMapping(FONT, 1, 0, FONT_BOLD)
    addMapping(FONT, 0, 1, FONT)
    addMapping(FONT, 1, 1, FONT_BOLD)
    _registered = True
