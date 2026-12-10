"""Личная карточка сотрудника: создание, просмотр, изменение, увольнение."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from cafe.bootstrap import AppContext
from cafe.formatting import shift_label
from cafe.models import EmployeeStatus, User
from cafe.services.errors import ValidationError
from cafe.ui.common import messages
from cafe.ui.common.employee_form import EmployeeForm
from cafe.ui.common.widgets import Dialog


class EmployeeCardDialog(Dialog):
    def __init__(self, parent: tk.Misc, ctx: AppContext, actor: User, user_id: int | None) -> None:
        super().__init__(parent, "Новый сотрудник", size=(900, 720))
        self._ctx = ctx
        self._actor = actor
        self._user: User | None = ctx.employees.get_employee(actor, user_id) if user_id else None
        self.changed = False

        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        self.form = EmployeeForm(body, ctx.storage, lock_status=True)
        user = self._user
        read_only = user is not None and user.status == EmployeeStatus.FIRED
        if user is None:
            ttk.Label(body, text="Новый сотрудник", style="Title.TLabel").pack(anchor="w")
            ttk.Label(body, text="Заполните все поля карточки, добавьте фотографию и скан договора.").pack(anchor="w")
        else:
            self.title(f"Карточка сотрудника: {user.full_name}")
            ttk.Label(body, text=user.full_name, style="Title.TLabel").pack(anchor="w")
            self.form.load(user)
            if user.id == actor.id:
                self.form.role.configure(state="disabled")
            if read_only:
                ttk.Label(body, text="Сотрудник уволен. Карточка доступна только для просмотра.",
                          style="Error.TLabel").pack(anchor="w")
                self.form.set_read_only(True)
        self.form.pack(fill="both", expand=True, pady=(8, 0))

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Закрыть", command=self.reject).pack(side="right", padx=3)
        if not read_only:
            ttk.Button(buttons, text="Сохранить", command=self.save).pack(side="right", padx=3)
        self.can_fire = user is not None and user.status == EmployeeStatus.ACTIVE and user.id != actor.id
        if self.can_fire:
            ttk.Button(buttons, text="Уволить", command=self.fire).pack(side="left")

    def save(self) -> None:
        self.form.clear_errors()
        data, format_errors = self.form.data()
        try:
            if format_errors:
                raise ValidationError.from_fields(format_errors)
            if self._user is None:
                user = self._ctx.employees.create_employee(self._actor, data)
                message = f"Сотрудник {user.full_name} добавлен."
            else:
                self._ctx.employees.update_employee(self._actor, self._user.id, data)
                message = "Изменения в карточке сохранены."
        except ValidationError as exc:
            self.form.show_errors(exc.field_errors)
            messages.show_error(self, exc)
            return
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, exc)
            return
        self.changed = True
        messages.show_info(self, message)
        self.accept()

    def fire(self) -> None:
        assert self._user is not None
        user = self._user
        if not messages.confirm(
            self,
            f"Уволить сотрудника {user.full_name}?\n\n"
            "Сотрудник не сможет войти в систему и будет снят с запланированных смен. Действие необратимо.",
            title="Увольнение",
        ):
            return
        result = messages.run_safely(self, self._ctx.employees.fire_employee, self._actor, user.id)
        if result is None:
            return
        self.changed = True
        text = f"Сотрудник {user.full_name} уволен."
        if result.removed_from_shifts:
            text += "\n\nСнят со смен:\n" + "\n".join(f"• {shift_label(s)}" for s in result.removed_from_shifts)
        if result.warnings:
            text += (
                "\n\nВнимание! После увольнения нарушены правила состава смен:\n"
                + "\n".join(f"• {w}" for w in result.warnings)
                + "\n\nОткройте раздел «Смены» и дополните состав."
            )
            messagebox.showwarning("Увольнение", text, parent=self)
        else:
            messages.show_info(self, text, title="Увольнение")
        self.accept()
