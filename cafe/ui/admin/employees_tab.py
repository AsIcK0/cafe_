"""Раздел «Сотрудники»."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.models import EmployeeStatus, User
from cafe.ui.admin.employee_card import EmployeeCardDialog
from cafe.ui.common import messages
from cafe.ui.common.widgets import MUTED, Row, Table, button_row


class EmployeesTab(ttk.Frame):
    def __init__(self, parent: tk.Misc, ctx: AppContext, user: User) -> None:
        super().__init__(parent, padding=6)
        self.ctx = ctx
        self.user = user
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 6))
        button_row(toolbar, [("Новый сотрудник", self.create_employee), ("Открыть карточку", self.open_selected),
                             ("Обновить", self.refresh)], side="left").pack(side="left")
        self.count_label = ttk.Label(toolbar)
        self.count_label.pack(side="right")
        self.table = Table(self, [("ФИО", 280), ("Роль", 120), ("Телефон", 140), ("Логин", 100),
                                  ("Дата рождения", 110), ("Дата приёма", 110), ("Статус", 90)], stretch=0, height=18)
        self.table.pack(fill="both", expand=True)
        self.table.on_activate(self.open_selected)
        self.refresh()

    def refresh(self) -> None:
        users = messages.run_safely(self, self.ctx.employees.list_employees, self.user)
        if users is None:
            return
        self.table.fill([
            Row(u.id, [u.full_name, u.role.label, u.phone, u.login, f"{u.birth_date:%d.%m.%Y}",
                       f"{u.hire_date:%d.%m.%Y}", u.status.label],
                color=MUTED if u.status == EmployeeStatus.FIRED else None)
            for u in users
        ])
        active = sum(1 for u in users if u.status == EmployeeStatus.ACTIVE)
        self.count_label.configure(text=f"Всего: {len(users)}, работают: {active}")

    def create_employee(self) -> None:
        dialog = messages.run_safely(self, EmployeeCardDialog, self, self.ctx, self.user, None)
        if dialog is not None:
            dialog.show()
        self.refresh()

    def open_selected(self) -> None:
        user_id = self.table.selected_id()
        if user_id is None:
            messages.show_info(self, "Выберите сотрудника в списке.", title="Сотрудники")
            return
        dialog = messages.run_safely(self, EmployeeCardDialog, self, self.ctx, self.user, user_id)
        if dialog is not None:
            dialog.show()
        self.refresh()
