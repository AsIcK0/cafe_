"""Главный экран официанта: заказы активной смены и свои неоплаченные из прошлых смен."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.formatting import format_money, shift_label
from cafe.models import OrderStatus, User
from cafe.services.order_service import WaiterView
from cafe.ui.common import messages
from cafe.ui.common.order_card import OrderCardDialog
from cafe.ui.common.order_list import ORDER_COLUMNS, ORDER_COMPOSITION_COLUMN, order_row
from cafe.ui.common.widgets import Table
from cafe.ui.role_window import RoleFrame
from cafe.ui.waiter.new_order_dialog import NewOrderDialog
from cafe.ui.waiter.report_window import WaiterReportWindow


class WaiterFrame(RoleFrame):
    def __init__(self, parent: tk.Misc, ctx: AppContext, user: User, on_logout: Callable[[], None]) -> None:
        super().__init__(parent, ctx, user, on_logout)
        self.view: WaiterView | None = None
        self.report_window: WaiterReportWindow | None = None

        self.shift_info = ttk.Label(self.content, wraplength=1100)
        self.shift_info.pack(anchor="w", pady=(0, 6))
        toolbar = ttk.Frame(self.content)
        toolbar.pack(fill="x", pady=(0, 6))
        self.new_button = ttk.Button(toolbar, text="Новый заказ", command=self.create_order)
        self.new_button.pack(side="left", padx=(0, 4))
        for text, command in (("Открыть карточку", self.open_selected), ("Обновить", self.refresh),
                              ("Отчёт официанта", self.open_report)):
            ttk.Button(toolbar, text=text, command=command).pack(side="left", padx=4)
        self.only_mine = tk.BooleanVar(value=False)
        ttk.Checkbutton(toolbar, text="Только мои заказы", variable=self.only_mine,
                        command=self._fill).pack(side="left", padx=8)
        self.summary = ttk.Label(toolbar)
        self.summary.pack(side="right")

        self.table = Table(self.content, ORDER_COLUMNS, stretch=ORDER_COMPOSITION_COLUMN, height=18)
        self.table.pack(fill="both", expand=True)
        self.table.on_activate(self.open_selected)
        ttk.Label(self.content, text="Жирным выделены ваши заказы. Оплата принимается в карточке готового заказа.",
                  style="Hint.TLabel").pack(anchor="w", pady=(4, 0))
        self.refresh()

    def refresh(self) -> None:
        view = messages.run_safely(self, self.ctx.orders.waiter_view, self.user)
        if view is None:
            return
        self.view = view
        if view.active_shift is None:
            text = "Сейчас нет активной смены. Создавать заказы нельзя."
        elif not view.assigned:
            text = (f"Активная смена: {shift_label(view.active_shift)}. "
                    "Вы не назначены на эту смену — создавать заказы нельзя.")
        else:
            tables = ", ".join(f"№{t.number}" for t in view.my_tables) or "не закреплены"
            text = f"Активная смена: {shift_label(view.active_shift)}. Ваши столики: {tables}."
        self.shift_info.configure(text=text)
        self.new_button.configure(state="normal" if view.assigned and view.my_tables else "disabled")
        self._fill()

    def _fill(self) -> None:
        if self.view is None:
            return
        orders = self.view.orders
        if self.only_mine.get():
            orders = [o for o in orders if o.waiter_id == self.user.id]
        self.table.fill([order_row(o, bold=o.waiter_id == self.user.id) for o in orders])
        mine = [o for o in self.view.orders if o.waiter_id == self.user.id and o.status != OrderStatus.PAID]
        self.summary.configure(text=f"Мои неоплаченные: {len(mine)} на {format_money(sum(o.total_kop for o in mine))}")

    def create_order(self) -> None:
        view = self.view
        if view is None or view.active_shift is None or not view.my_tables:
            return
        dialog = messages.run_safely(self, NewOrderDialog, self, self.ctx, self.user, view.active_shift,
                                     view.my_tables)
        if dialog is not None:
            dialog.show()
        self.refresh()

    def open_selected(self) -> None:
        order_id = self.table.selected_id()
        if order_id is None:
            messages.show_info(self, "Выберите заказ в списке.", title="Заказы")
            return
        dialog = messages.run_safely(self, OrderCardDialog, self, self.ctx, self.user, order_id)
        if dialog is not None:
            dialog.show()
        self.refresh()

    def open_report(self) -> None:
        if self.report_window is not None and self.report_window.winfo_exists():
            self.report_window.deiconify()
            self.report_window.lift()
            return
        window = messages.run_safely(self, WaiterReportWindow, self, self.ctx, self.user)
        if window is not None:
            self.report_window = window
            self.child_windows.append(window)
