"""Карточка заказа: вся информация о заказе и доступные пользователю действия."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from cafe.bootstrap import AppContext
from cafe.formatting import format_dt, format_money, order_number, shift_label
from cafe.models import Order, OrderStatus, User
from cafe.services.order_status import KITCHEN_ACTION_LABELS, next_kitchen_status
from cafe.services.permissions import Action, can
from cafe.ui.common.messages import run_safely
from cafe.ui.common.order_editor import OrderEditDialog
from cafe.ui.common.save_files import save_receipt
from cafe.ui.common.tables import STATUS_COLORS, Row, fill_table, make_table, open_dialog


class OrderCardDialog(QDialog):
    def __init__(self, ctx: AppContext, actor: User, order_id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self.actor = actor
        self.order_id = order_id
        self.changed = False
        self.order: Order | None = None

        self._labels: dict[str, QLabel] = {}
        info = QFormLayout()
        for key, caption in (
            ("number", "Номер заказа"),
            ("status", "Статус"),
            ("created", "Создан"),
            ("updated", "Изменён"),
            ("shift", "Смена"),
            ("waiter", "Официант"),
            ("table", "Столик"),
            ("guests", "Количество клиентов"),
        ):
            label = QLabel()
            self._labels[key] = label
            info.addRow(caption + ":", label)

        self.items_table = make_table(["Блюдо", "Цена", "Кол-во", "Сумма"], stretch_column=0)
        self.total_label = QLabel()

        self.receipt_box = QGroupBox("Приходно-кассовый ордер")
        self.receipt_label = QLabel()
        receipt_layout = QVBoxLayout(self.receipt_box)
        receipt_layout.addWidget(self.receipt_label)

        self.actions = QHBoxLayout()
        close = QPushButton("Закрыть")
        close.clicked.connect(self.accept)
        bottom = QHBoxLayout()
        bottom.addLayout(self.actions)
        bottom.addStretch(1)
        bottom.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addLayout(info)
        layout.addWidget(QLabel("<b>Состав заказа</b>"))
        layout.addWidget(self.items_table, 1)
        layout.addWidget(self.total_label)
        layout.addWidget(self.receipt_box)
        layout.addLayout(bottom)
        self.resize(640, 600)
        self.reload()

    # ---------------------------------------------------------------- загрузка

    def reload(self) -> None:
        order = self.ctx.orders.get_order(self.actor, self.order_id)
        self.order = order
        self.setWindowTitle(f"Карточка заказа {order_number(order)}")
        color = STATUS_COLORS[order.status].name()
        self._labels["number"].setText(f"<b>{order_number(order)}</b>")
        self._labels["status"].setText(f"<b style='color:{color}'>{order.status.label}</b>")
        self._labels["created"].setText(format_dt(order.created_at))
        self._labels["updated"].setText(format_dt(order.updated_at))
        self._labels["shift"].setText(shift_label(order.shift))
        self._labels["waiter"].setText(order.waiter.full_name)
        self._labels["table"].setText(f"№ {order.table.number}")
        self._labels["guests"].setText(str(order.guests_count))
        fill_table(self.items_table, [
            Row(item.id, [item.menu_item.name, format_money(item.unit_price_kop), item.quantity,
                          format_money(item.line_total_kop)])
            for item in order.items
        ])
        self.total_label.setText(f"<b>Итого: {format_money(order.total_kop)}</b>")

        receipt = order.receipt
        self.receipt_box.setVisible(receipt is not None)
        if receipt is not None:
            self.receipt_label.setText(
                f"ПКО № {receipt.number} от {format_dt(receipt.created_at)}<br>"
                f"Сумма: {format_money(receipt.amount_kop)}, расчёт: {receipt.payment_method.label.lower()}<br>"
                f"Официант: {receipt.waiter.full_name}"
            )
        self._build_actions()

    def _build_actions(self) -> None:
        while self.actions.count():
            widget = self.actions.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        for button in self.action_buttons():
            self.actions.addWidget(button)

    def action_buttons(self) -> list[QPushButton]:
        """Кнопки действий для текущего пользователя (дополняются на этапе официанта и повара)."""
        assert self.order is not None
        buttons: list[QPushButton] = []
        if can(self.actor, Action.EDIT_ORDER) and self.order.status != OrderStatus.PAID:
            edit = QPushButton("Редактировать")
            edit.clicked.connect(self._edit)
            buttons.append(edit)
        if can(self.actor, Action.KITCHEN):
            target = next_kitchen_status(self.order.status)
            if target is not None:
                button = QPushButton(f"{KITCHEN_ACTION_LABELS[target]} → «{target.label}»")
                button.clicked.connect(lambda _=False, t=target: self._change_status(t))
                buttons.append(button)
        if (
            can(self.actor, Action.PAY_ORDER)
            and self.order.waiter_id == self.actor.id
            and self.order.status == OrderStatus.READY
        ):
            pay = QPushButton("Принять оплату → «Оплачен»")
            pay.clicked.connect(self._pay)
            buttons.append(pay)
        if self.order.receipt is not None:
            receipt = QPushButton("Сохранить ПКО в PDF…")
            receipt.clicked.connect(lambda: save_receipt(self, self.order))
            buttons.append(receipt)
        return buttons

    def _pay(self) -> None:
        from cafe.ui.waiter.payment_dialog import PaymentDialog

        assert self.order is not None
        order = self.order
        if open_dialog(self, lambda: PaymentDialog(self.ctx, self.actor, order, self)) == QDialog.DialogCode.Accepted:
            self.changed = True
        self.reload()

    # ---------------------------------------------------------------- действия

    def _change_status(self, target: OrderStatus) -> None:
        if run_safely(self, self.ctx.orders.change_status, self.actor, self.order_id, target) is not None:
            self.changed = True
        self.reload()

    def _edit(self) -> None:
        assert self.order is not None
        order = self.order
        if open_dialog(self, lambda: OrderEditDialog(self.ctx, self.actor, order, self)) == QDialog.DialogCode.Accepted:
            self.changed = True
            self.reload()
