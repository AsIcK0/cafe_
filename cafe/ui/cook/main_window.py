"""Главный экран повара: неоплаченные заказы активной смены, автообновление раз в 10 секунд."""
from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable
from datetime import datetime
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.formatting import order_composition, shift_label
from cafe.models import Order, User
from cafe.services.errors import ServiceError
from cafe.ui.common import messages
from cafe.ui.common.order_card import OrderCardDialog
from cafe.ui.common.widgets import STATUS_COLORS, Row, Table, button_row
from cafe.ui.role_window import RoleFrame

log = logging.getLogger(__name__)

REFRESH_INTERVAL_MS = 10_000
KITCHEN_COLUMNS = [("№", 50), ("Принят", 70), ("Ждёт", 70), ("Столик", 60), ("Официант", 130), ("Клиентов", 70),
                   ("Состав", 460), ("Статус", 100)]


class CookFrame(RoleFrame):
    def __init__(self, parent: tk.Misc, ctx: AppContext, user: User, on_logout: Callable[[], None]) -> None:
        super().__init__(parent, ctx, user, on_logout)
        self.shift_info = ttk.Label(self.content, wraplength=1100)
        self.shift_info.pack(anchor="w", pady=(0, 6))
        toolbar = ttk.Frame(self.content)
        toolbar.pack(fill="x", pady=(0, 6))
        button_row(toolbar, [("Открыть карточку", self.open_selected), ("Обновить", self.refresh)],
                   side="left").pack(side="left")
        self.updated_label = ttk.Label(toolbar, style="Hint.TLabel")
        self.updated_label.pack(side="right")
        self.table = Table(self.content, KITCHEN_COLUMNS, stretch=6, height=18)
        self.table.pack(fill="both", expand=True)
        self.table.on_activate(self.open_selected)
        ttk.Label(self.content, text="Список обновляется автоматически каждые 10 секунд. "
                                     "Статус заказа меняется в его карточке.", style="Hint.TLabel").pack(anchor="w")
        self._timer: str | None = None
        self.refresh()

    def refresh(self) -> None:
        """Обновляет список и планирует следующее обновление через 10 секунд."""
        if self._timer is not None:
            self.after_cancel(self._timer)
        self._timer = self.after(REFRESH_INTERVAL_MS, self.refresh)
        # ошибки показываются в строке состояния, чтобы автообновление не засыпало окнами сообщений
        try:
            view = self.ctx.orders.kitchen_view(self.user)
        except ServiceError as exc:
            self.updated_label.configure(text=exc.message, style="Error.TLabel")
            return
        except Exception:  # noqa: BLE001
            log.exception("Ошибка обновления списка повара")
            self.updated_label.configure(text=messages.UNEXPECTED_ERROR_TEXT.splitlines()[0], style="Error.TLabel")
            return
        if view.active_shift is None:
            self.shift_info.configure(text="Сейчас нет активной смены.")
        elif not view.assigned:
            self.shift_info.configure(text=f"Активная смена: {shift_label(view.active_shift)}. "
                                           "Вы не назначены на эту смену.")
        else:
            self.shift_info.configure(text=f"Активная смена: {shift_label(view.active_shift)}. "
                                           f"Неоплаченных заказов: {len(view.orders)}.")
        now = self.ctx.clock.now()
        self.table.fill([self._row(o, now) for o in view.orders])
        self.updated_label.configure(text=f"Обновлено в {now:%H:%M:%S}", style="Hint.TLabel")

    @staticmethod
    def _row(order: Order, now: datetime) -> Row:
        waiting = max(int((now - order.created_at).total_seconds() // 60), 0)
        return Row(order.id, [order.id, f"{order.created_at:%H:%M}", f"{waiting} мин", order.table.number,
                              order.waiter.short_name, order.guests_count, order_composition(order),
                              order.status.label], color=STATUS_COLORS[order.status])

    def open_selected(self) -> None:
        order_id = self.table.selected_id()
        if order_id is None:
            messages.show_info(self, "Выберите заказ в списке.", title="Заказы")
            return
        dialog = messages.run_safely(self, OrderCardDialog, self, self.ctx, self.user, order_id)
        if dialog is not None:
            dialog.show()
        self.refresh()

    def destroy(self) -> None:
        if self._timer is not None:
            self.after_cancel(self._timer)
            self._timer = None
        super().destroy()
