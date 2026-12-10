"""Форма личной карточки сотрудника (первый запуск и раздел «Сотрудники»)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cafe.models import EmployeeStatus, Role, User
from cafe.services.employee_service import EmployeeData
from cafe.services.file_storage import FileKind, FileStorage
from cafe.ui.common.file_drop_field import FileDropField
from cafe.ui.common.widgets import DateEntry

_ROLE_PLACEHOLDER = "— выберите —"


class EmployeeForm(ttk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        storage: FileStorage,
        *,
        fixed_role: Role | None = None,
        lock_status: bool = False,
    ) -> None:
        super().__init__(parent)
        self._storage = storage
        self._roles = list(Role)
        self._statuses = list(EmployeeStatus)

        self.last_name = ttk.Entry(self, width=36)
        self.first_name = ttk.Entry(self, width=36)
        middle = ttk.Frame(self)
        self.middle_name = ttk.Entry(middle, width=24)
        self.no_middle_var = tk.BooleanVar(value=False)
        self.no_middle_name = ttk.Checkbutton(middle, text="нет отчества", variable=self.no_middle_var,
                                              command=self._on_no_middle_name)
        self.middle_name.pack(side="left")
        self.no_middle_name.pack(side="left", padx=8)
        self.birth_date = DateEntry(self)
        self.phone = ttk.Entry(self, width=36)
        self.address = ttk.Entry(self, width=36)
        self.role = ttk.Combobox(self, state="readonly", width=33,
                                 values=[_ROLE_PLACEHOLDER] + [r.label for r in self._roles])
        self.role.current(0)
        if fixed_role is not None:
            self.role.current(self._roles.index(fixed_role) + 1)
            self.role.configure(state="disabled")
        self.hire_date = DateEntry(self)
        self.login = ttk.Entry(self, width=36)
        password_box = ttk.Frame(self)
        self.password = ttk.Entry(password_box, width=36, show="•")
        self.password_hint = ttk.Label(password_box, text="не меньше 6 символов", style="Hint.TLabel")
        self.password.pack(anchor="w")
        self.password_hint.pack(anchor="w")
        self.status = ttk.Combobox(self, state="readonly", width=33, values=[s.label for s in self._statuses])
        self.status.current(0)
        if lock_status:
            self.status.configure(state="disabled")

        files = ttk.Frame(self)
        ttk.Label(files, text="Фотография *\n(JPG, PNG, до 10 МБ)").pack(anchor="w")
        self.photo = FileDropField(files, FileKind.PHOTO)
        self.photo.pack(anchor="w", pady=(2, 2))
        self.photo_error = ttk.Label(files, style="Error.TLabel", wraplength=260)
        self.photo_error.pack(anchor="w")
        ttk.Label(files, text="Скан трудового договора *\n(PDF, JPG, PNG, до 10 МБ)").pack(anchor="w", pady=(8, 0))
        self.contract = FileDropField(files, FileKind.CONTRACT)
        self.contract.pack(anchor="w", pady=(2, 2))
        self.contract_error = ttk.Label(files, style="Error.TLabel", wraplength=260)
        self.contract_error.pack(anchor="w")

        rows = [
            ("Фамилия *", self.last_name, "last_name"),
            ("Имя *", self.first_name, "first_name"),
            ("Отчество *", middle, "middle_name"),
            ("Дата рождения *", self.birth_date, "birth_date"),
            ("Телефон *", self.phone, "phone"),
            ("Адрес *", self.address, "address"),
            ("Роль *", self.role, "role"),
            ("Дата приёма *", self.hire_date, "hire_date"),
            ("Логин *", self.login, "login"),
            ("Пароль *", password_box, "password"),
            ("Статус *", self.status, "status"),
        ]
        self._error_labels: dict[str, ttk.Label] = {
            "photo_file": self.photo_error,
            "contract_file": self.contract_error,
        }
        for index, (caption, widget, field) in enumerate(rows):
            ttk.Label(self, text=caption).grid(row=2 * index, column=0, sticky="nw", padx=(0, 8), pady=(4, 0))
            widget.grid(row=2 * index, column=1, sticky="w", pady=(4, 0))
            error = ttk.Label(self, style="Error.TLabel", wraplength=340)
            error.grid(row=2 * index + 1, column=1, sticky="w")
            self._error_labels[field] = error
        files.grid(row=0, column=2, rowspan=2 * len(rows), sticky="n", padx=(24, 0))
        ttk.Label(self, text="* — обязательные поля", style="Hint.TLabel").grid(
            row=2 * len(rows), column=0, columnspan=2, sticky="w", pady=(8, 0))

    # ---------------------------------------------------------------- данные

    def data(self) -> tuple[EmployeeData, dict[str, str]]:
        """Данные формы и ошибки формата (например, дата в неверном формате)."""
        format_errors: dict[str, str] = {}
        dates = {}
        for field, widget, label in (("birth_date", self.birth_date, "Дата рождения"),
                                     ("hire_date", self.hire_date, "Дата приёма")):
            try:
                dates[field] = widget.value()
            except ValueError:
                dates[field] = None
                format_errors[field] = f"{label}: введите дату в формате ДД.ММ.ГГГГ."
        role_index = self.role.current()
        no_middle = self.no_middle_var.get()
        data = EmployeeData(
            last_name=self.last_name.get(),
            first_name=self.first_name.get(),
            middle_name="" if no_middle else self.middle_name.get(),
            no_middle_name=no_middle,
            birth_date=dates["birth_date"],
            phone=self.phone.get(),
            address=self.address.get(),
            role=self._roles[role_index - 1] if role_index > 0 else None,
            hire_date=dates["hire_date"],
            login=self.login.get(),
            password=self.password.get(),
            status=self._statuses[self.status.current()],
            photo_file=self.photo.new_file(),
            contract_file=self.contract.new_file(),
        )
        return data, format_errors

    def load(self, user: User) -> None:
        """Заполняет форму данными существующего сотрудника (режим редактирования)."""
        for entry, value in ((self.last_name, user.last_name), (self.first_name, user.first_name),
                             (self.phone, user.phone), (self.address, user.address), (self.login, user.login)):
            entry.delete(0, "end")
            entry.insert(0, value)
        self.no_middle_var.set(user.no_middle_name)
        self.middle_name.configure(state="normal")
        self.middle_name.delete(0, "end")
        self.middle_name.insert(0, user.middle_name or "")
        self._on_no_middle_name()
        self.birth_date.set_value(user.birth_date)
        self.hire_date.set_value(user.hire_date)
        if str(self.role.cget("state")) != "disabled":
            self.role.current(self._roles.index(user.role) + 1)
        self.password.delete(0, "end")
        self.password_hint.configure(text="оставьте пустым, чтобы не менять")
        self.status.current(self._statuses.index(user.status))
        self.photo.set_existing(self._storage.absolute(user.photo_path))
        self.contract.set_existing(self._storage.absolute(user.contract_path))

    def set_read_only(self, read_only: bool) -> None:
        state = "disabled" if read_only else "normal"
        for entry in (self.last_name, self.first_name, self.middle_name, self.phone, self.address, self.login,
                      self.password):
            entry.configure(state=state)
        self.birth_date.set_enabled(not read_only)
        self.hire_date.set_enabled(not read_only)
        self.role.configure(state="disabled" if read_only else "readonly")
        self.no_middle_name.configure(state=state)
        self.photo.set_read_only(read_only)
        self.contract.set_read_only(read_only)

    # ---------------------------------------------------------------- ошибки

    def show_errors(self, field_errors: dict[str, str]) -> None:
        self.clear_errors()
        for field, message in field_errors.items():
            label = self._error_labels.get(field)
            if label is not None:
                label.configure(text=message)
        self.photo.set_error("photo_file" in field_errors)
        self.contract.set_error("contract_file" in field_errors)

    def error_text(self, field: str) -> str:
        label = self._error_labels.get(field)
        return str(label.cget("text")) if label else ""

    def clear_errors(self) -> None:
        for label in self._error_labels.values():
            label.configure(text="")
        self.photo.set_error(False)
        self.contract.set_error(False)

    def _on_no_middle_name(self) -> None:
        if self.no_middle_var.get():
            self.middle_name.delete(0, "end")
            self.middle_name.configure(state="disabled")
            self._error_labels["middle_name"].configure(text="")
        else:
            self.middle_name.configure(state="normal")
