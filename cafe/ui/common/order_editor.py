"""Редактор заказа: столик, количество клиентов, позиции меню."""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.formatting import format_money, order_number, table_label
from cafe.models import CafeTable, MenuItem, Order, User
from cafe.services.errors import ValidationError
from cafe.services.order_service import MAX_GUESTS, MAX_QUANTITY, OrderData, OrderLine
from cafe.ui.common import messages
from cafe.ui.common.widgets import Dialog, Row, Table, button_row

_TABLE_PLACEHOLDER = "— выберите столик —"


@dataclass
class _Line:
    menu_item_id: int
    name: str
    price_kop: int
    quantity: int


class OrderEditorWidget(ttk.Frame):
    def __init__(self, parent: tk.Misc, tables: list[CafeTable], menu: list[MenuItem]) -> None:
        super().__init__(parent)
        self._tables: list[CafeTable] = []
        self._menu = menu
        self._lines: list[_Line] = []

        form = ttk.Frame(self)
        ttk.Label(form, text="Столик *").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.table_combo = ttk.Combobox(form, state="readonly", width=32)
        self.table_combo.grid(row=0, column=1, sticky="w")
        ttk.Label(form, text="Количество клиентов *").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        self.guests = ttk.Spinbox(form, from_=1, to=MAX_GUESTS, width=6)
        self.guests.set(1)
        self.guests.grid(row=1, column=1, sticky="w", pady=4)
        self.error_label = ttk.Label(form, style="Error.TLabel", wraplength=600)
        self.error_label.grid(row=2, column=0, columnspan=2, sticky="w")
        form.pack(fill="x")
        self.set_tables(tables)

        ttk.Label(self, text="Позиции заказа *", style="Bold.TLabel").pack(anchor="w", pady=(8, 2))
        add_row = ttk.Frame(self)
        self.menu_combo = ttk.Combobox(
            add_row, state="readonly", width=56, height=20,
            values=[f"{m.category} · {m.name} — {format_money(m.price_kop)}" for m in menu],
        )
        if menu:
            self.menu_combo.current(0)
        self.qty = ttk.Spinbox(add_row, from_=1, to=MAX_QUANTITY, width=5)
        self.qty.set(1)
        self.add_button = ttk.Button(add_row, text="Добавить в заказ", command=self.add_current)
        self.menu_combo.pack(side="left", fill="x", expand=True)
        ttk.Label(add_row, text="Кол-во:").pack(side="left", padx=(8, 2))
        self.qty.pack(side="left")
        self.add_button.pack(side="left", padx=(8, 0))
        add_row.pack(fill="x")

        self.items = Table(self, [("Блюдо", 300), ("Цена", 90, "e"), ("Кол-во", 60, "center"), ("Сумма", 100, "e")],
                           stretch=0, height=8)
        self.items.pack(fill="both", expand=True, pady=4)
        line_buttons = button_row(self, [("−1", lambda: self.change_quantity(-1)),
                                         ("+1", lambda: self.change_quantity(1)),
                                         ("Удалить позицию", self.remove_selected)], side="left")
        line_buttons.pack(anchor="w")
        self.total_label = ttk.Label(self, style="Bold.TLabel")
        self.total_label.pack(anchor="e", pady=(4, 0))
        self._refresh_items()

    # ---------------------------------------------------------------- API

    def set_tables(self, tables: list[CafeTable]) -> None:
        current = self.table_id()
        self._tables = list(tables)
        self.table_combo.configure(values=[_TABLE_PLACEHOLDER] + [table_label(t) for t in self._tables])
        ids = [t.id for t in self._tables]
        self.table_combo.current(ids.index(current) + 1 if current in ids else 0)

    def select_table(self, table_id: int) -> None:
        ids = [t.id for t in self._tables]
        if table_id in ids:
            self.table_combo.current(ids.index(table_id) + 1)

    def table_id(self) -> int | None:
        index = self.table_combo.current()
        return self._tables[index - 1].id if index > 0 else None

    def load_order(self, order: Order) -> None:
        if order.table_id not in [t.id for t in self._tables]:
            self.set_tables(self._tables + [order.table])
        self.select_table(order.table_id)
        self.guests.set(order.guests_count)
        self._lines = [_Line(i.menu_item_id, i.menu_item.name, i.unit_price_kop, i.quantity) for i in order.items]
        self._refresh_items()

    def data(self) -> OrderData:
        try:
            guests = int(self.guests.get())
        except ValueError:
            guests = 0
        return OrderData(
            table_id=self.table_id(),
            guests_count=guests,
            items=[OrderLine(line.menu_item_id, line.quantity) for line in self._lines],
        )

    def total_kop(self) -> int:
        return sum(line.price_kop * line.quantity for line in self._lines)

    def show_errors(self, field_errors: dict[str, str]) -> None:
        self.error_label.configure(text="\n".join(field_errors.values()))

    # ---------------------------------------------------------------- позиции

    def add_current(self) -> None:
        index = self.menu_combo.current()
        if index < 0:
            return
        item = self._menu[index]
        try:
            qty = max(1, min(int(self.qty.get()), MAX_QUANTITY))
        except ValueError:
            qty = 1
        for line in self._lines:
            if line.menu_item_id == item.id:
                line.quantity = min(line.quantity + qty, MAX_QUANTITY)
                break
        else:
            self._lines.append(_Line(item.id, item.name, item.price_kop, qty))
        self.qty.set(1)
        self._refresh_items(select=item.id)

    def change_quantity(self, delta: int) -> None:
        selected = self.items.selected_id()
        for line in self._lines:
            if line.menu_item_id == selected:
                line.quantity = max(1, min(line.quantity + delta, MAX_QUANTITY))
        self._refresh_items(select=selected)

    def remove_selected(self) -> None:
        selected = self.items.selected_id()
        self._lines = [line for line in self._lines if line.menu_item_id != selected]
        self._refresh_items()

    def _refresh_items(self, select: int | None = None) -> None:
        self.items.fill([
            Row(line.menu_item_id, [line.name, format_money(line.price_kop), line.quantity,
                                    format_money(line.price_kop * line.quantity)])
            for line in self._lines
        ])
        if select is not None:
            ids = [line.menu_item_id for line in self._lines]
            if select in ids:
                self.items.select_index(ids.index(select))
        self.total_label.configure(text=f"Итого: {format_money(self.total_kop())}")


class OrderEditDialog(Dialog):
    """Редактирование неоплаченного заказа администратором."""

    def __init__(self, parent: tk.Misc, ctx: AppContext, actor: User, order: Order) -> None:
        super().__init__(parent, f"Редактирование заказа {order_number(order)}", size=(760, 600))
        self._ctx = ctx
        self._actor = actor
        self._order_id = order.id
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        self.editor = OrderEditorWidget(body, ctx.orders.list_tables(actor), ctx.orders.list_menu(actor))
        self.editor.load_order(order)
        self.editor.pack(fill="both", expand=True)
        ttk.Label(body, text="При изменении состава блюд статус заказа вернётся в «Принят».",
                  style="Hint.TLabel").pack(anchor="w", pady=(6, 0))
        button_row(body, [("Сохранить", self.save), ("Отмена", self.reject)]).pack(anchor="e", pady=(8, 0))

    def save(self) -> None:
        self.editor.show_errors({})
        try:
            result = self._ctx.orders.update_order(self._actor, self._order_id, self.editor.data())
        except ValidationError as exc:
            self.editor.show_errors(exc.field_errors)
            messages.show_error(self, exc)
            return
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, exc)
            return
        if result.status_reset:
            messages.show_info(self, "Заказ сохранён. Состав блюд изменён — статус возвращён в «Принят».")
        else:
            messages.show_info(self, "Заказ сохранён.")
        self.accept()
