"""Форма личной карточки сотрудника (используется при первом запуске и в разделе «Сотрудники»)."""
from __future__ import annotations

from datetime import date

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from cafe.models import EmployeeStatus, Role, User
from cafe.services.employee_service import EmployeeData
from cafe.services.file_storage import FileKind, FileStorage
from cafe.ui.common.file_drop_field import FileDropField
from cafe.ui.common.widgets import OptionalDateEdit, set_error_state


class EmployeeForm(QWidget):
    def __init__(
        self,
        storage: FileStorage,
        *,
        fixed_role: Role | None = None,
        lock_status: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._storage = storage
        today = date.today()

        self.last_name = QLineEdit()
        self.first_name = QLineEdit()
        self.middle_name = QLineEdit()
        for edit in (self.last_name, self.first_name, self.middle_name):
            edit.setMaxLength(100)
        self.no_middle_name = QCheckBox("нет отчества")
        self.no_middle_name.toggled.connect(self._on_no_middle_name)

        self.birth_date = OptionalDateEdit(default_page=date(today.year - 25, today.month, 1))
        self.phone = QLineEdit()
        self.phone.setPlaceholderText("+7 900 123-45-67")
        self.phone.setMaxLength(20)
        self.address = QLineEdit()
        self.address.setMaxLength(255)

        self.role = QComboBox()
        self.role.addItem("— выберите —", None)
        for role in Role:
            self.role.addItem(role.label, role.value)
        if fixed_role is not None:
            self.role.setCurrentIndex(self.role.findData(fixed_role.value))
            self.role.setEnabled(False)

        self.hire_date = OptionalDateEdit()
        self.login = QLineEdit()
        self.login.setMaxLength(50)
        self.login.setPlaceholderText("латинские буквы и цифры")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_hint = QLabel("не меньше 6 символов")
        self.password_hint.setStyleSheet("color: #757575; font-size: 11px;")

        self.status = QComboBox()
        for status in EmployeeStatus:
            self.status.addItem(status.label, status.value)
        if lock_status:
            self.status.setEnabled(False)

        self.photo = FileDropField(FileKind.PHOTO)
        self.contract = FileDropField(FileKind.CONTRACT)

        middle_row = QHBoxLayout()
        middle_row.addWidget(self.middle_name, 1)
        middle_row.addWidget(self.no_middle_name)
        password_box = QVBoxLayout()
        password_box.setSpacing(2)
        password_box.addWidget(self.password)
        password_box.addWidget(self.password_hint)

        form = QFormLayout()
        form.addRow("Фамилия *", self.last_name)
        form.addRow("Имя *", self.first_name)
        form.addRow("Отчество *", middle_row)
        form.addRow("Дата рождения *", self.birth_date)
        form.addRow("Телефон *", self.phone)
        form.addRow("Адрес *", self.address)
        form.addRow("Роль *", self.role)
        form.addRow("Дата приёма *", self.hire_date)
        form.addRow("Логин *", self.login)
        form.addRow("Пароль *", password_box)
        form.addRow("Статус *", self.status)

        files = QVBoxLayout()
        for caption, field in (
            ("Фотография *\n(JPG, PNG, до 10 МБ)", self.photo),
            ("Скан трудового договора *\n(PDF, JPG, PNG, до 10 МБ)", self.contract),
        ):
            label = QLabel(caption)
            label.setWordWrap(True)
            files.addWidget(label)
            files.addWidget(field)
        files.addStretch(1)

        columns = QHBoxLayout()
        columns.addLayout(form, 3)
        columns.addSpacing(16)
        columns.addLayout(files, 2)

        note = QLabel("* — обязательные поля")
        note.setStyleSheet("color: #757575;")
        root = QVBoxLayout(self)
        root.addLayout(columns)
        root.addWidget(note)

        self._field_widgets: dict[str, QWidget] = {
            "last_name": self.last_name,
            "first_name": self.first_name,
            "middle_name": self.middle_name,
            "birth_date": self.birth_date,
            "phone": self.phone,
            "address": self.address,
            "role": self.role,
            "hire_date": self.hire_date,
            "login": self.login,
            "password": self.password,
            "status": self.status,
            "photo_file": self.photo,
            "contract_file": self.contract,
        }

    # ---------------------------------------------------------------- данные

    def data(self) -> EmployeeData:
        role_value = self.role.currentData()
        status_value = self.status.currentData()
        return EmployeeData(
            last_name=self.last_name.text(),
            first_name=self.first_name.text(),
            middle_name="" if self.no_middle_name.isChecked() else self.middle_name.text(),
            no_middle_name=self.no_middle_name.isChecked(),
            birth_date=self.birth_date.value(),
            phone=self.phone.text(),
            address=self.address.text(),
            role=Role(role_value) if role_value else None,
            hire_date=self.hire_date.value(),
            login=self.login.text(),
            password=self.password.text(),
            status=EmployeeStatus(status_value) if status_value else None,
            photo_file=self.photo.new_file(),
            contract_file=self.contract.new_file(),
        )

    def load(self, user: User) -> None:
        """Заполняет форму данными существующего сотрудника (режим редактирования)."""
        self.last_name.setText(user.last_name)
        self.first_name.setText(user.first_name)
        self.no_middle_name.setChecked(user.no_middle_name)
        self.middle_name.setText(user.middle_name or "")
        self.birth_date.set_value(user.birth_date)
        self.phone.setText(user.phone)
        self.address.setText(user.address)
        self.role.setCurrentIndex(self.role.findData(user.role.value))
        self.hire_date.set_value(user.hire_date)
        self.login.setText(user.login)
        self.password.clear()
        self.password_hint.setText("оставьте пустым, чтобы не менять")
        self.status.setCurrentIndex(self.status.findData(user.status.value))
        self.photo.set_existing(self._storage.absolute(user.photo_path))
        self.contract.set_existing(self._storage.absolute(user.contract_path))

    def set_read_only(self, read_only: bool) -> None:
        for widget in self._field_widgets.values():
            if isinstance(widget, FileDropField):
                widget.add_button.setEnabled(not read_only)
                widget.setAcceptDrops(not read_only)
            elif isinstance(widget, QLineEdit):
                widget.setReadOnly(read_only)
            else:
                widget.setEnabled(not read_only)
        self.no_middle_name.setEnabled(not read_only)

    # ---------------------------------------------------------------- ошибки

    def show_errors(self, field_errors: dict[str, str]) -> None:
        self.clear_errors()
        first: QWidget | None = None
        for field, message in field_errors.items():
            widget = self._field_widgets.get(field)
            if widget is not None:
                set_error_state(widget, message)
                first = first or widget
        if first is not None:
            first.setFocus()

    def clear_errors(self) -> None:
        for widget in self._field_widgets.values():
            set_error_state(widget, None)

    def _on_no_middle_name(self, checked: bool) -> None:
        self.middle_name.setEnabled(not checked)
        if checked:
            self.middle_name.clear()
            set_error_state(self.middle_name, None)
