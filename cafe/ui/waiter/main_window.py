"""Главное окно официанта: заказы активной смены и свои неоплаченные из прошлых смен."""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton

from cafe.bootstrap import AppContext
from cafe.formatting import format_money, shift_label
from cafe.models import OrderStatus, User
from cafe.services.order_service import WaiterView
from cafe.ui.common.messages import run_safely, show_error, show_info
from cafe.ui.common.order_card import OrderCardDialog
from cafe.ui.common.order_list import ORDER_COMPOSITION_COLUMN, ORDER_HEADERS, order_row
from cafe.ui.common.tables import fill_table, make_table, open_dialog, selected_id
from cafe.ui.role_window import RoleWindow
from cafe.ui.waiter.new_order_dialog import NewOrderDialog
from cafe.ui.waiter.report_window import WaiterReportWindow


class WaiterMainWindow(RoleWindow):
    def __init__(self, ctx: AppContext, user: User) -> None:
        super().__init__(ctx, user, "Официант")
        self.view: WaiterView | None = None
        self.report_window: WaiterReportWindow | None = None

        self.shift_info = QLabel()
        self.shift_info.setWordWrap(True)

        self.new_button = QPushButton("Новый заказ")
        self.new_button.clicked.connect(self.create_order)
        open_button = QPushButton("Открыть карточку")
        open_button.clicked.connect(self.open_selected)
        refresh_button = QPushButton("Обновить")
        refresh_button.clicked.connect(self.refresh)
        report_button = QPushButton("Отчёт официанта")
        report_button.clicked.connect(self.open_report)
        self.only_mine = QCheckBox("Только мои заказы")
        self.only_mine.toggled.connect(self._fill)
        self.summary = QLabel()

        toolbar = QHBoxLayout()
        for widget in (self.new_button, open_button, refresh_button, report_button, self.only_mine):
            toolbar.addWidget(widget)
        self.toolbar = toolbar
        toolbar.addStretch(1)
        toolbar.addWidget(self.summary)

        self.table = make_table(ORDER_HEADERS, stretch_column=ORDER_COMPOSITION_COLUMN)
        self.table.doubleClicked.connect(lambda _: self.open_selected())
        hint = QLabel("Жирным выделены ваши заказы. Оплата принимается в карточке готового заказа.")
        hint.setStyleSheet("color: #757575;")

        self.content_layout.addWidget(self.shift_info)
        self.content_layout.addLayout(toolbar)
        self.content_layout.addWidget(self.table, 1)
        self.content_layout.addWidget(hint)
        self.refresh()

    def refresh(self) -> None:
        view = run_safely(self, self.ctx.orders.waiter_view, self.user)
        if view is None:
            return
        self.view = view
        if view.active_shift is None:
            text = "<b>Сейчас нет активной смены.</b> Создавать заказы нельзя."
        elif not view.assigned:
            text = (f"Активная смена: <b>{shift_label(view.active_shift)}</b>. "
                    "Вы не назначены на эту смену — создавать заказы нельзя.")
        else:
            tables = ", ".join(f"№{t.number}" for t in view.my_tables) or "не закреплены"
            text = f"Активная смена: <b>{shift_label(view.active_shift)}</b>. Ваши столики: <b>{tables}</b>."
        self.shift_info.setText(text)
        self.new_button.setEnabled(view.assigned and bool(view.my_tables))
        self._fill()

    def _fill(self) -> None:
        if self.view is None:
            return
        orders = self.view.orders
        if self.only_mine.isChecked():
            orders = [o for o in orders if o.waiter_id == self.user.id]
        fill_table(self.table, [order_row(o, bold=o.waiter_id == self.user.id) for o in orders])
        mine_unpaid = [o for o in self.view.orders if o.waiter_id == self.user.id and o.status != OrderStatus.PAID]
        self.summary.setText(
            f"Мои неоплаченные: {len(mine_unpaid)} на {format_money(sum(o.total_kop for o in mine_unpaid))}"
        )

    def create_order(self) -> None:
        view = self.view
        if view is None or view.active_shift is None or not view.my_tables:
            return
        open_dialog(self, lambda: NewOrderDialog(self.ctx, self.user, view.active_shift, view.my_tables, self))
        self.refresh()

    def open_report(self) -> None:
        if self.report_window is not None:
            self.report_window.raise_()
            self.report_window.activateWindow()
            return
        try:
            window = WaiterReportWindow(self.ctx, self.user, self)
        except Exception as exc:  # noqa: BLE001
            show_error(self, exc)
            return
        window.destroyed.connect(lambda: setattr(self, "report_window", None))
        self.report_window = window
        window.show()

    def open_selected(self) -> None:
        order_id = selected_id(self.table)
        if order_id is None:
            show_info(self, "Выберите заказ в списке.", title="Заказы")
            return
        open_dialog(self, lambda: OrderCardDialog(self.ctx, self.user, order_id, self))
        self.refresh()
