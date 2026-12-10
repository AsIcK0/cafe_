"""Создание заказа официантом."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.formatting import order_number, shift_label
from cafe.models import CafeTable, Shift, User
from cafe.services.errors import ValidationError
from cafe.ui.common import messages
from cafe.ui.common.order_editor import OrderEditorWidget
from cafe.ui.common.widgets import Dialog, button_row


class NewOrderDialog(Dialog):
    def __init__(self, parent: tk.Misc, ctx: AppContext, actor: User, shift: Shift, tables: list[CafeTable]) -> None:
        super().__init__(parent, "Новый заказ", size=(760, 600))
        self._ctx = ctx
        self._actor = actor
        self.created_order_id: int | None = None
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Новый заказ", style="Title.TLabel").pack(anchor="w")
        ttk.Label(body, text=f"Смена {shift_label(shift)}. Доступны только закреплённые за вами столики.").pack(
            anchor="w", pady=(0, 8))
        self.editor = OrderEditorWidget(body, tables, ctx.orders.list_menu(actor))
        if len(tables) == 1:
            self.editor.select_table(tables[0].id)
        self.editor.pack(fill="both", expand=True)
        button_row(body, [("Создать заказ", self.save), ("Отмена", self.reject)]).pack(anchor="e", pady=(8, 0))

    def save(self) -> None:
        self.editor.show_errors({})
        try:
            order = self._ctx.orders.create_order(self._actor, self.editor.data())
        except ValidationError as exc:
            self.editor.show_errors(exc.field_errors)
            messages.show_error(self, exc)
            return
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, exc)
            return
        self.created_order_id = order.id
        messages.show_info(self, f"Заказ {order_number(order)} создан. Статус: «{order.status.label}».")
        self.accept()
