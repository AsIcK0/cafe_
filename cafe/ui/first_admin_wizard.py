"""Создание учётной записи администратора при первом запуске с пустой БД."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cafe import APP_NAME
from cafe.bootstrap import AppContext
from cafe.models import Role, User
from cafe.services.errors import ValidationError
from cafe.ui.common import messages
from cafe.ui.common.employee_form import EmployeeForm
from cafe.ui.common.widgets import Dialog, button_row


class FirstAdminDialog(Dialog):
    def __init__(self, parent: tk.Misc, ctx: AppContext) -> None:
        super().__init__(parent, f"{APP_NAME} — первый запуск", size=(900, 720))
        self._ctx = ctx
        self.created_user: User | None = None
        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Первый запуск", style="Title.TLabel").pack(anchor="w")
        ttk.Label(body, wraplength=820, text=(
            "В базе данных ещё нет сотрудников. Заполните карточку администратора — с этой учётной записью "
            "вы войдёте в систему и добавите остальных сотрудников."
        )).pack(anchor="w", pady=(2, 10))
        self.form = EmployeeForm(body, ctx.storage, fixed_role=Role.ADMIN, lock_status=True)
        self.form.pack(fill="both", expand=True)
        button_row(body, [("Создать администратора", self.create), ("Отмена", self.reject)]).pack(anchor="e")

    def create(self) -> None:
        self.form.clear_errors()
        data, format_errors = self.form.data()
        try:
            if format_errors:
                raise ValidationError.from_fields(format_errors)
            self.created_user = self._ctx.employees.create_first_admin(data)
        except ValidationError as exc:
            self.form.show_errors(exc.field_errors)
            messages.show_error(self, exc)
            return
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, exc)
            return
        messages.show_info(self, "Администратор создан. Войдите в систему с указанным логином и паролем.")
        self.accept()
