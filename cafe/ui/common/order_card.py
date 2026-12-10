"""Карточка заказа: вся информация о заказе и доступные пользователю действия."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.formatting import format_dt, format_money, order_number, shift_label
from cafe.models import Order, OrderStatus, User
from cafe.services.order_status import KITCHEN_ACTION_LABELS, next_kitchen_status
from cafe.services.permissions import Action, can
from cafe.ui.common import messages
from cafe.ui.common.order_editor import OrderEditDialog
from cafe.ui.common.save_files import save_receipt
from cafe.ui.common.widgets import STATUS_COLORS, Dialog, Row, Table


class OrderCardDialog(Dialog):
    def __init__(self, parent: tk.Misc, ctx: AppContext, actor: User, order_id: int) -> None:
        super().__init__(parent, "Карточка заказа", size=(680, 620))
        self.ctx = ctx
        self.actor = actor
        self.order_id = order_id
        self.changed = False
        self.order: Order | None = None

        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        info = ttk.Frame(body)
        info.pack(fill="x")
        self._values: dict[str, ttk.Label] = {}
        for row, (key, caption) in enumerate((
            ("number", "Номер заказа"), ("status", "Статус"), ("created", "Создан"), ("updated", "Изменён"),
            ("shift", "Смена"), ("waiter", "Официант"), ("table", "Столик"), ("guests", "Количество клиентов"),
        )):
            ttk.Label(info, text=caption + ":").grid(row=row, column=0, sticky="w", padx=(0, 12))
            value = ttk.Label(info)
            value.grid(row=row, column=1, sticky="w")
            self._values[key] = value

        ttk.Label(body, text="Состав заказа", style="Bold.TLabel").pack(anchor="w", pady=(10, 2))
        self.items = Table(body, [("Блюдо", 300), ("Цена", 90, "e"), ("Кол-во", 60, "center"), ("Сумма", 100, "e")],
                           stretch=0, height=7)
        self.items.pack(fill="both", expand=True)
        self.total_label = ttk.Label(body, style="Bold.TLabel")
        self.total_label.pack(anchor="e", pady=4)

        self.receipt_box = ttk.LabelFrame(body, text="Приходно-кассовый ордер", padding=6)
        self.receipt_label = ttk.Label(self.receipt_box, justify="left")
        self.receipt_label.pack(anchor="w")

        bottom = ttk.Frame(body)
        bottom.pack(fill="x", side="bottom", pady=(8, 0))
        self.actions = ttk.Frame(bottom)
        self.actions.pack(side="left")
        ttk.Button(bottom, text="Закрыть", command=self.accept).pack(side="right")
        self.reload()

    # ---------------------------------------------------------------- загрузка

    def reload(self) -> None:
        order = self.ctx.orders.get_order(self.actor, self.order_id)
        self.order = order
        self.title(f"Карточка заказа {order_number(order)}")
        v = self._values
        v["number"].configure(text=order_number(order), style="Bold.TLabel")
        v["status"].configure(text=order.status.label, foreground=STATUS_COLORS[order.status], style="Bold.TLabel")
        v["created"].configure(text=format_dt(order.created_at))
        v["updated"].configure(text=format_dt(order.updated_at))
        v["shift"].configure(text=shift_label(order.shift))
        v["waiter"].configure(text=order.waiter.full_name)
        v["table"].configure(text=f"№ {order.table.number}")
        v["guests"].configure(text=str(order.guests_count))
        self.items.fill([
            Row(item.id, [item.menu_item.name, format_money(item.unit_price_kop), item.quantity,
                          format_money(item.line_total_kop)])
            for item in order.items
        ])
        self.total_label.configure(text=f"Итого: {format_money(order.total_kop)}")
        receipt = order.receipt
        if receipt is not None:
            self.receipt_label.configure(text=(
                f"ПКО № {receipt.number} от {format_dt(receipt.created_at)}\n"
                f"Сумма: {format_money(receipt.amount_kop)}, расчёт: {receipt.payment_method.label.lower()}\n"
                f"Официант: {receipt.waiter.full_name}"
            ))
            self.receipt_box.pack(fill="x", pady=(4, 0))
        else:
            self.receipt_box.pack_forget()
        for child in self.actions.winfo_children():
            child.destroy()
        for text, command in self.action_buttons():
            ttk.Button(self.actions, text=text, command=command).pack(side="left", padx=(0, 6))

    def action_buttons(self) -> list[tuple[str, Callable[[], None]]]:
        """Действия, доступные текущему пользователю (права проверяет и сервис)."""
        assert self.order is not None
        order = self.order
        actions: list[tuple[str, Callable[[], None]]] = []
        if can(self.actor, Action.EDIT_ORDER) and order.status != OrderStatus.PAID:
            actions.append(("Редактировать", self.edit))
        if can(self.actor, Action.KITCHEN):
            target = next_kitchen_status(order.status)
            if target is not None:
                actions.append((f"{KITCHEN_ACTION_LABELS[target]} → «{target.label}»",
                                lambda t=target: self.change_status(t)))
        if can(self.actor, Action.PAY_ORDER) and order.waiter_id == self.actor.id and order.status == OrderStatus.READY:
            actions.append(("Принять оплату → «Оплачен»", self.pay))
        if order.receipt is not None:
            actions.append(("Сохранить ПКО в PDF…", lambda: save_receipt(self, order)))
        return actions

    # ---------------------------------------------------------------- действия

    def change_status(self, target: OrderStatus) -> None:
        if messages.run_safely(self, self.ctx.orders.change_status, self.actor, self.order_id, target) is not None:
            self.changed = True
        self.reload()

    def edit(self) -> None:
        assert self.order is not None
        dialog = messages.run_safely(self, OrderEditDialog, self, self.ctx, self.actor, self.order)
        if dialog is not None and dialog.show():
            self.changed = True
            self.reload()

    def pay(self) -> None:
        from cafe.ui.waiter.payment_dialog import PaymentDialog

        assert self.order is not None
        dialog = PaymentDialog(self, self.ctx, self.actor, self.order)
        if dialog.show():
            self.changed = True
        self.reload()
