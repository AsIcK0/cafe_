"""Приём оплаты: выбор способа оплаты, подтверждение, формирование ПКО."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QLabel,
    QMessageBox,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from cafe.bootstrap import AppContext
from cafe.formatting import format_money, order_composition, order_number
from cafe.models import Order, PaymentMethod, User
from cafe.ui.common.messages import confirm, show_error
from cafe.ui.common.save_files import save_receipt


class PaymentDialog(QDialog):
    def __init__(self, ctx: AppContext, actor: User, order: Order, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._actor = actor
        self._order = order
        self.paid_order: Order | None = None
        self.setWindowTitle(f"Оплата заказа {order_number(order)}")

        info = QLabel(
            f"<h3>Заказ {order_number(order)}, столик № {order.table.number}</h3>"
            f"{order_composition(order)}<br><br>"
            f"К оплате: <b style='font-size:16px'>{format_money(order.total_kop)}</b>"
        )
        info.setWordWrap(True)

        self.methods = QButtonGroup(self)
        box = QGroupBox("Способ оплаты")
        box_layout = QVBoxLayout(box)
        for method in PaymentMethod:
            radio = QRadioButton(f"{method.label} расчёт")
            radio.setProperty("method", method.value)
            self.methods.addButton(radio)
            box_layout.addWidget(radio)

        buttons = QDialogButtonBox()
        self.pay_button = buttons.addButton("Принять оплату", QDialogButtonBox.ButtonRole.AcceptRole)
        self.pay_button.setEnabled(False)
        buttons.addButton("Отмена", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self._pay)
        buttons.rejected.connect(self.reject)
        self.methods.buttonToggled.connect(lambda *_: self.pay_button.setEnabled(self.method() is not None))

        layout = QVBoxLayout(self)
        layout.addWidget(info)
        layout.addWidget(box)
        layout.addWidget(QLabel("После оплаты будет сформирован приходно-кассовый ордер (ПКО)."))
        layout.addWidget(buttons)
        self.resize(460, 320)

    def method(self) -> PaymentMethod | None:
        button = self.methods.checkedButton()
        return PaymentMethod(button.property("method")) if button else None

    def _pay(self) -> None:
        method = self.method()
        if method is None:
            show_error(self, "Выберите способ оплаты.")
            return
        order = self._order
        if not confirm(
            self,
            f"Принять оплату заказа {order_number(order)} на сумму {format_money(order.total_kop)}"
            f" ({method.label.lower()} расчёт)?\n\nБудет сформирован ПКО. Действие необратимо.",
            title="Подтверждение оплаты",
            yes_text="Принять оплату",
        ):
            return
        try:
            self.paid_order = self._ctx.payments.pay_order(self._actor, order.id, method)
        except Exception as exc:  # noqa: BLE001
            show_error(self, exc)
            return
        receipt = self.paid_order.receipt
        assert receipt is not None
        answer = QMessageBox.question(
            self, "Оплата принята",
            f"Оплата принята. Сформирован ПКО № {receipt.number} на сумму {format_money(receipt.amount_kop)}.\n\n"
            "Сохранить ПКО в PDF?",
        )
        if answer == QMessageBox.StandardButton.Yes:
            save_receipt(self, self.paid_order)
        self.accept()
