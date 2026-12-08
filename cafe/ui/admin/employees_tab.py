"""Раздел «Сотрудники»."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from cafe.bootstrap import AppContext
from cafe.models import EmployeeStatus, User
from cafe.ui.admin.employee_card import EmployeeCardDialog
from cafe.ui.common.messages import run_safely, show_info
from cafe.ui.common.tables import MUTED, Row, fill_table, make_table, open_dialog, selected_id


class EmployeesTab(QWidget):
    def __init__(self, ctx: AppContext, user: User) -> None:
        super().__init__()
        self.ctx = ctx
        self.user = user

        new_button = QPushButton("Новый сотрудник")
        new_button.clicked.connect(self.create_employee)
        open_button = QPushButton("Открыть карточку")
        open_button.clicked.connect(self.open_selected)
        refresh_button = QPushButton("Обновить")
        refresh_button.clicked.connect(self.refresh)
        self.count_label = QLabel()

        toolbar = QHBoxLayout()
        toolbar.addWidget(new_button)
        toolbar.addWidget(open_button)
        toolbar.addWidget(refresh_button)
        toolbar.addStretch(1)
        toolbar.addWidget(self.count_label)

        self.table = make_table(
            ["ФИО", "Роль", "Телефон", "Логин", "Дата рождения", "Дата приёма", "Статус"], stretch_column=0
        )
        self.table.doubleClicked.connect(lambda _: self.open_selected())

        layout = QVBoxLayout(self)
        layout.addLayout(toolbar)
        layout.addWidget(self.table, 1)
        self.refresh()

    def refresh(self) -> None:
        users = run_safely(self, self.ctx.employees.list_employees, self.user)
        if users is None:
            return
        fill_table(self.table, [
            Row(
                u.id,
                [u.full_name, u.role.label, u.phone, u.login, f"{u.birth_date:%d.%m.%Y}",
                 f"{u.hire_date:%d.%m.%Y}", u.status.label],
                color=MUTED if u.status == EmployeeStatus.FIRED else None,
            )
            for u in users
        ])
        active = sum(1 for u in users if u.status == EmployeeStatus.ACTIVE)
        self.count_label.setText(f"Всего: {len(users)}, работают: {active}")

    def create_employee(self) -> None:
        open_dialog(self, lambda: EmployeeCardDialog(self.ctx, self.user, None, self))
        self.refresh()

    def open_selected(self) -> None:
        user_id = selected_id(self.table)
        if user_id is None:
            show_info(self, "Выберите сотрудника в списке.", title="Сотрудники")
            return
        open_dialog(self, lambda: EmployeeCardDialog(self.ctx, self.user, user_id, self))
        self.refresh()
