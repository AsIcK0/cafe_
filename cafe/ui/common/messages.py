"""Сообщения пользователю: ошибки, информация, подтверждения."""
from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox
from typing import TypeVar

from cafe.services.errors import ServiceError

log = logging.getLogger(__name__)
T = TypeVar("T")

UNEXPECTED_ERROR_TEXT = (
    "Произошла непредвиденная ошибка. Действие не выполнено.\n"
    "Подробности записаны в журнал (папка data/logs)."
)


def _parent(widget: tk.Misc | None) -> tk.Misc | None:
    return widget.winfo_toplevel() if widget is not None else None


def show_error(parent: tk.Misc | None, error: BaseException | str, title: str = "Ошибка") -> None:
    if isinstance(error, ServiceError):
        text = error.message
    elif isinstance(error, str):
        text = error
    else:
        log.error("Непредвиденная ошибка", exc_info=error)
        text = UNEXPECTED_ERROR_TEXT
    messagebox.showwarning(title, text, parent=_parent(parent))


def show_info(parent: tk.Misc | None, text: str, title: str = "Готово") -> None:
    messagebox.showinfo(title, text, parent=_parent(parent))


def confirm(parent: tk.Misc | None, text: str, title: str = "Подтверждение") -> bool:
    return messagebox.askyesno(title, text, icon=messagebox.WARNING, default=messagebox.NO, parent=_parent(parent))


def ask_yes_no(parent: tk.Misc | None, text: str, title: str) -> bool:
    return messagebox.askyesno(title, text, parent=_parent(parent))


def run_safely(parent: tk.Misc | None, func: Callable[..., T], *args, **kwargs) -> T | None:
    """Вызывает func; при ошибке показывает понятное сообщение и возвращает None."""
    try:
        return func(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 — интерфейс не должен падать
        show_error(parent, exc)
        return None
