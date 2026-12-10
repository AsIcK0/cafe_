"""Раздел «Заказы» администратора: все заказы с фильтрами по смене и статусу."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.formatting import format_money, shift_label
from cafe.models import OrderStatus, User
from cafe.services.shift_service import ShiftState
from cafe.ui.common import messages
from cafe.ui.common.order_card import OrderCardDialog
from cafe.ui.common.order_list import ORDER_COLUMNS, ORDER_COMPOSITION_COLUMN, order_row
from cafe.ui.common.widgets import Table, button_row


class OrdersTab(ttk.Frame):
    def __init__(self, parent: tk.Misc, ctx: AppContext, user: User) -> None:
        super().__init__(parent, padding=6)
        self.ctx = ctx
        self.user = user
        self._shift_ids: list[int | None] = [None]
        self._statuses: list[OrderStatus | None] = [None, *OrderStatus]

        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 6))
        ttk.Label(toolbar, text="Смена:").pack(side="left")
        self.shift_filter = ttk.Combobox(toolbar, state="readonly", width=34)
        self.shift_filter.pack(side="left", padx=(4, 12))
        ttk.Label(toolbar, text="Статус:").pack(side="left")
        self.status_filter = ttk.Combobox(toolbar, state="readonly", width=14,
                                          values=["Все статусы"] + [s.label for s in OrderStatus])
        self.status_filter.current(0)
        self.status_filter.pack(side="left", padx=(4, 12))
        button_row(toolbar, [("Открыть карточку", self.open_selected), ("Обновить", self.refresh)],
                   side="left").pack(side="left")
        self.summary = ttk.Label(toolbar)
        self.summary.pack(side="right")
        self.shift_filter.bind("<<ComboboxSelected>>", lambda _e: self.reload_orders())
        self.status_filter.bind("<<ComboboxSelected>>", lambda _e: self.reload_orders())

        self.table = Table(self, ORDER_COLUMNS, stretch=ORDER_COMPOSITION_COLUMN, height=18)
        self.table.pack(fill="both", expand=True)
        self.table.on_activate(self.open_selected)
        self.refresh()

    def refresh(self) -> None:
        shifts = messages.run_safely(self, self.ctx.shifts.list_shifts, self.user)
        if shifts is None:
            return
        current = self.selected_shift_id()
        self._shift_ids = [None] + [s.id for s in shifts]
        labels = ["Все смены"] + [
            shift_label(s) + (" (активная)" if self.ctx.shifts.state(s) == ShiftState.ACTIVE else "") for s in shifts
        ]
        self.shift_filter.configure(values=labels)
        self.shift_filter.current(self._shift_ids.index(current) if current in self._shift_ids else 0)
        self.reload_orders()

    def selected_shift_id(self) -> int | None:
        index = self.shift_filter.current()
        return self._shift_ids[index] if 0 <= index < len(self._shift_ids) else None

    def set_filters(self, shift_index: int = 0, status: OrderStatus | None = None) -> None:
        self.shift_filter.current(shift_index)
        self.status_filter.current(self._statuses.index(status))
        self.reload_orders()

    def reload_orders(self) -> None:
        status = self._statuses[max(self.status_filter.current(), 0)]
        orders = messages.run_safely(self, self.ctx.orders.list_all_orders, self.user, self.selected_shift_id(), status)
        if orders is None:
            return
        self.table.fill([order_row(o) for o in orders])
        self.summary.configure(text=f"Заказов: {len(orders)} на сумму {format_money(sum(o.total_kop for o in orders))}")

    def open_selected(self) -> None:
        order_id = self.table.selected_id()
        if order_id is None:
            messages.show_info(self, "Выберите заказ в списке.", title="Заказы")
            return
        dialog = messages.run_safely(self, OrderCardDialog, self, self.ctx, self.user, order_id)
        if dialog is not None:
            dialog.show()
        self.reload_orders()
