"""Главное окно администратора: «Сотрудники», «Заказы», «Смены», «Отчёты»."""
from __future__ import annotations

from PySide6.QtWidgets import QTabWidget

from cafe.bootstrap import AppContext
from cafe.models import User
from cafe.ui.admin.employees_tab import EmployeesTab
from cafe.ui.admin.orders_tab import OrdersTab
from cafe.ui.admin.reports_tab import ReportsTab
from cafe.ui.admin.shifts_tab import ShiftsTab
from cafe.ui.role_window import RoleWindow


class AdminMainWindow(RoleWindow):
    def __init__(self, ctx: AppContext, user: User) -> None:
        super().__init__(ctx, user, "Администратор")
        self.employees_tab = EmployeesTab(ctx, user)
        self.orders_tab = OrdersTab(ctx, user)
        self.shifts_tab = ShiftsTab(ctx, user)
        self.reports_tab = ReportsTab(ctx, user)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.employees_tab, "Сотрудники")
        self.tabs.addTab(self.orders_tab, "Заказы")
        self.tabs.addTab(self.shifts_tab, "Смены")
        self.tabs.addTab(self.reports_tab, "Отчёты")
        self.tabs.currentChanged.connect(self._tab_changed)
        self.content_layout.addWidget(self.tabs, 1)

    def _tab_changed(self, _index: int) -> None:
        widget = self.tabs.currentWidget()
        refresh = getattr(widget, "refresh", None)
        if callable(refresh):
            refresh()
