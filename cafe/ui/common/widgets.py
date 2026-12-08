"""Небольшие общие виджеты и помощники."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, QEvent, QObject
from PySide6.QtWidgets import QDateEdit, QWidget

_EMPTY_DATE = QDate(1900, 1, 1)


class OptionalDateEdit(QDateEdit):
    """Поле даты, которое может быть не заполнено (показывает «не указана»)."""

    def __init__(self, default_page: date | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCalendarPopup(True)
        self.setDisplayFormat("dd.MM.yyyy")
        self.setMinimumDate(_EMPTY_DATE)
        self.setMaximumDate(QDate(2100, 12, 31))
        self.setSpecialValueText("не указана")
        self.setDate(_EMPTY_DATE)
        self._default_page = default_page or date.today()
        self.calendarWidget().installEventFilter(self)

    def value(self) -> date | None:
        current = self.date()
        return None if current == _EMPTY_DATE else current.toPython()

    def set_value(self, value: date | None) -> None:
        self.setDate(QDate(value.year, value.month, value.day) if value else _EMPTY_DATE)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        # при пустом значении календарь открывается на разумной странице, а не на 1900 годе
        if obj is self.calendarWidget() and event.type() == QEvent.Type.Show and self.value() is None:
            self.calendarWidget().setCurrentPage(self._default_page.year, self._default_page.month)
        return super().eventFilter(obj, event)


def set_error_state(widget: QWidget, message: str | None) -> None:
    """Подсвечивает поле с ошибкой (стиль задаётся свойством error в общей таблице стилей)."""
    widget.setProperty("error", bool(message))
    widget.setToolTip(message or "")
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()
