"""Главный экран администратора: «Сотрудники», «Заказы», «Смены», «Отчёты»."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.models import User
from cafe.ui.admin.employees_tab import EmployeesTab
from cafe.ui.admin.orders_tab import OrdersTab
from cafe.ui.admin.reports_tab import ReportsTab
from cafe.ui.admin.shifts_tab import ShiftsTab
from cafe.ui.role_window import RoleFrame


class AdminFrame(RoleFrame):
    def __init__(self, parent: tk.Misc, ctx: AppContext, user: User, on_logout: Callable[[], None]) -> None:
        super().__init__(parent, ctx, user, on_logout)
        self.tabs = ttk.Notebook(self.content)
        self.employees_tab = EmployeesTab(self.tabs, ctx, user)
        self.orders_tab = OrdersTab(self.tabs, ctx, user)
        self.shifts_tab = ShiftsTab(self.tabs, ctx, user)
        self.reports_tab = ReportsTab(self.tabs, ctx, user)
        for tab, title in ((self.employees_tab, "Сотрудники"), (self.orders_tab, "Заказы"),
                           (self.shifts_tab, "Смены"), (self.reports_tab, "Отчёты")):
            self.tabs.add(tab, text=title)
        self.tabs.pack(fill="both", expand=True)
        self.tabs.bind("<<NotebookTabChanged>>", self._tab_changed)

    def tab_titles(self) -> list[str]:
        return [self.tabs.tab(t, "text") for t in self.tabs.tabs()]

    def _tab_changed(self, _event: tk.Event) -> None:
        widget = self.nametowidget(self.tabs.select())
        refresh = getattr(widget, "refresh", None)
        if callable(refresh):
            refresh()
