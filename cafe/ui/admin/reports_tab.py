"""Раздел «Отчёты» администратора."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from cafe.bootstrap import AppContext
from cafe.formatting import shift_label
from cafe.models import User
from cafe.services.shift_service import ShiftState
from cafe.ui.common.messages import run_safely
from cafe.ui.common.report_view import ReportView


class ReportsTab(QWidget):
    def __init__(self, ctx: AppContext, user: User) -> None:
        super().__init__()
        self.ctx = ctx
        self.user = user

        self.shift_combo = QComboBox()
        self.shift_combo.setMinimumWidth(280)
        orders_button = QPushButton("Сформировать")
        orders_button.clicked.connect(self.build_orders_report)
        orders_box = QGroupBox("Отчёт о заказах, полученных от клиентов, за смену")
        orders_layout = QHBoxLayout(orders_box)
        orders_layout.addWidget(QLabel("Смена:"))
        orders_layout.addWidget(self.shift_combo, 1)
        orders_layout.addWidget(orders_button)

        revenue_button = QPushButton("Сформировать")
        revenue_button.clicked.connect(self.build_revenue_report)
        revenue_box = QGroupBox("Отчёт о выручке за активную смену")
        revenue_layout = QHBoxLayout(revenue_box)
        revenue_layout.addWidget(QLabel("Оплаченные заказы, наличный и безналичный расчёт"), 1)
        revenue_layout.addWidget(revenue_button)

        top = QHBoxLayout()
        top.addWidget(orders_box, 3)
        top.addWidget(revenue_box, 2)

        self.view = ReportView()
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.view, 1)
        self.refresh()

    def refresh(self) -> None:
        shifts = run_safely(self, self.ctx.reports.report_shifts, self.user)
        if shifts is None:
            return
        current = self.shift_combo.currentData()
        self.shift_combo.clear()
        for s in shifts:
            suffix = " (активная)" if self.ctx.shifts.state(s) == ShiftState.ACTIVE else ""
            self.shift_combo.addItem(shift_label(s) + suffix, s.id)
        if self.shift_combo.count() == 0:
            self.shift_combo.addItem("— нет начавшихся смен —", None)
        index = self.shift_combo.findData(current)
        self.shift_combo.setCurrentIndex(max(index, 0))

    def build_orders_report(self) -> None:
        shift_id = self.shift_combo.currentData()
        if shift_id is None:
            return
        report = run_safely(self, self.ctx.reports.orders_report, self.user, shift_id)
        if report is not None:
            self.view.set_report(report)

    def build_revenue_report(self) -> None:
        report = run_safely(self, self.ctx.reports.revenue_report, self.user)
        if report is not None:
            self.view.set_report(report)
