"""Сообщения пользователю: ошибки, информация, подтверждения."""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TypeVar

from PySide6.QtWidgets import QMessageBox, QWidget

from cafe.services.errors import ServiceError

log = logging.getLogger(__name__)
T = TypeVar("T")

UNEXPECTED_ERROR_TEXT = (
    "Произошла непредвиденная ошибка. Действие не выполнено.\n"
    "Подробности записаны в журнал (папка data/logs)."
)


def show_error(parent: QWidget | None, error: BaseException | str, title: str = "Ошибка") -> None:
    if isinstance(error, ServiceError):
        text = error.message
    elif isinstance(error, str):
        text = error
    else:
        log.error("Непредвиденная ошибка", exc_info=error)
        text = UNEXPECTED_ERROR_TEXT
    QMessageBox.warning(parent, title, text)


def show_info(parent: QWidget | None, text: str, title: str = "Готово") -> None:
    QMessageBox.information(parent, title, text)


def confirm(parent: QWidget | None, text: str, title: str = "Подтверждение", yes_text: str = "Да") -> bool:
    box = QMessageBox(QMessageBox.Icon.Question, title, text, parent=parent)
    yes = box.addButton(yes_text, QMessageBox.ButtonRole.YesRole)
    no = box.addButton("Отмена", QMessageBox.ButtonRole.NoRole)
    box.setDefaultButton(no)
    box.exec()
    return box.clickedButton() is yes


def run_safely(parent: QWidget | None, func: Callable[..., T], *args, **kwargs) -> T | None:
    """Вызывает func; при ошибке показывает понятное сообщение и возвращает None."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 — интерфейс не должен падать
        show_error(parent, exc)
        return None
