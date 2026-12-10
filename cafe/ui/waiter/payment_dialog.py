"""Приём оплаты: выбор способа оплаты, подтверждение, формирование ПКО."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.formatting import format_money, order_composition, order_number
from cafe.models import Order, PaymentMethod, User
from cafe.ui.common import messages
from cafe.ui.common.save_files import save_receipt
from cafe.ui.common.widgets import Dialog


class PaymentDialog(Dialog):
    def __init__(self, parent: tk.Misc, ctx: AppContext, actor: User, order: Order) -> None:
        super().__init__(parent, f"Оплата заказа {order_number(order)}", size=(480, 340))
        self._ctx = ctx
        self._actor = actor
        self._order = order
        self.paid_order: Order | None = None

        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"Заказ {order_number(order)}, столик № {order.table.number}",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(body, text=order_composition(order), wraplength=440).pack(anchor="w", pady=4)
        ttk.Label(body, text=f"К оплате: {format_money(order.total_kop)}", style="Title.TLabel").pack(anchor="w")

        box = ttk.LabelFrame(body, text="Способ оплаты", padding=6)
        box.pack(fill="x", pady=8)
        self.method_var = tk.StringVar(value="")
        for method in PaymentMethod:
            ttk.Radiobutton(box, text=f"{method.label} расчёт", value=method.value, variable=self.method_var,
                            command=self._method_changed).pack(anchor="w")
        ttk.Label(body, text="После оплаты будет сформирован приходно-кассовый ордер (ПКО).",
                  style="Hint.TLabel").pack(anchor="w")
        buttons = ttk.Frame(body)
        buttons.pack(fill="x", side="bottom")
        ttk.Button(buttons, text="Отмена", command=self.reject).pack(side="right")
        self.pay_button = ttk.Button(buttons, text="Принять оплату", command=self.pay, state="disabled")
        self.pay_button.pack(side="right", padx=6)

    def method(self) -> PaymentMethod | None:
        value = self.method_var.get()
        return PaymentMethod(value) if value else None

    def select_method(self, method: PaymentMethod) -> None:
        self.method_var.set(method.value)
        self._method_changed()

    def _method_changed(self) -> None:
        self.pay_button.configure(state="normal" if self.method() else "disabled")

    def pay(self) -> None:
        method = self.method()
        if method is None:
            messages.show_error(self, "Выберите способ оплаты.")
            return
        order = self._order
        if not messages.confirm(
            self,
            f"Принять оплату заказа {order_number(order)} на сумму {format_money(order.total_kop)}"
            f" ({method.label.lower()} расчёт)?\n\nБудет сформирован ПКО. Действие необратимо.",
            title="Подтверждение оплаты",
        ):
            return
        try:
            self.paid_order = self._ctx.payments.pay_order(self._actor, order.id, method)
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, exc)
            return
        receipt = self.paid_order.receipt
        assert receipt is not None
        if messages.ask_yes_no(
            self,
            f"Оплата принята. Сформирован ПКО № {receipt.number} на сумму {format_money(receipt.amount_kop)}.\n\n"
            "Сохранить ПКО в PDF?",
            title="Оплата принята",
        ):
            save_receipt(self, self.paid_order)
        self.accept()
