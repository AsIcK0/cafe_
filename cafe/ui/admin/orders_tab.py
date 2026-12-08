"""Раздел «Заказы» администратора: все заказы с фильтрами по смене и статусу."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from cafe.bootstrap import AppContext
from cafe.formatting import format_money, shift_label
from cafe.models import OrderStatus, User
from cafe.services.shift_service import ShiftState
from cafe.ui.common.messages import run_safely, show_info
from cafe.ui.common.order_card import OrderCardDialog
from cafe.ui.common.order_list import ORDER_COMPOSITION_COLUMN, ORDER_HEADERS, order_row
from cafe.ui.common.tables import fill_table, make_table, open_dialog, selected_id


class OrdersTab(QWidget):
    def __init__(self, ctx: AppContext, user: User) -> None:
        super().__init__()
        self.ctx = ctx
        self.user = user

        self.shift_filter = QComboBox()
        self.shift_filter.setMinimumWidth(260)
        self.status_filter = QComboBox()
        self.status_filter.addItem("Все статусы", None)
        for status in OrderStatus:
            self.status_filter.addItem(status.label, status.value)
        self.shift_filter.currentIndexChanged.connect(self._reload_orders)
        self.status_filter.currentIndexChanged.connect(self._reload_orders)

        open_button = QPushButton("Открыть карточку")
        open_button.clicked.connect(self.open_selected)
        refresh_button = QPushButton("Обновить")
        refresh_button.clicked.connect(self.refresh)
        self.summary = QLabel()

        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Смена:"))
        toolbar.addWidget(self.shift_filter)
        toolbar.addWidget(QLabel("Статус:"))
        toolbar.addWidget(self.status_filter)
        toolbar.addWidget(open_button)
        toolbar.addWidget(refresh_button)
        toolbar.addStretch(1)
        toolbar.addWidget(self.summary)

        self.table = make_table(ORDER_HEADERS, stretch_column=ORDER_COMPOSITION_COLUMN)
        self.table.doubleClicked.connect(lambda _: self.open_selected())

        layout = QVBoxLayout(self)
        layout.addLayout(toolbar)
        layout.addWidget(self.table, 1)
        self.refresh()

    def refresh(self) -> None:
        shifts = run_safely(self, self.ctx.shifts.list_shifts, self.user)
        if shifts is None:
            return
        current = self.shift_filter.currentData()
        self.shift_filter.blockSignals(True)
        self.shift_filter.clear()
        self.shift_filter.addItem("Все смены", None)
        for s in shifts:
            suffix = " (активная)" if self.ctx.shifts.state(s) == ShiftState.ACTIVE else ""
            self.shift_filter.addItem(shift_label(s) + suffix, s.id)
        self.shift_filter.setCurrentIndex(max(self.shift_filter.findData(current), 0))
        self.shift_filter.blockSignals(False)
        self._reload_orders()

    def _reload_orders(self) -> None:
        status_value = self.status_filter.currentData()
        orders = run_safely(
            self, self.ctx.orders.list_all_orders, self.user,
            self.shift_filter.currentData(), OrderStatus(status_value) if status_value else None,
        )
        if orders is None:
            return
        fill_table(self.table, [order_row(o) for o in orders])
        total = sum(o.total_kop for o in orders)
        self.summary.setText(f"Заказов: {len(orders)} на сумму {format_money(total)}")

    def open_selected(self) -> None:
        order_id = selected_id(self.table)
        if order_id is None:
            show_info(self, "Выберите заказ в списке.", title="Заказы")
            return
        open_dialog(self, lambda: OrderCardDialog(self.ctx, self.user, order_id, self))
        self._reload_orders()
