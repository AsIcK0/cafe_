"""Личная карточка сотрудника: создание, просмотр, изменение, увольнение."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from cafe.bootstrap import AppContext
from cafe.formatting import shift_label
from cafe.models import EmployeeStatus, User
from cafe.services.errors import ValidationError
from cafe.ui.common.employee_form import EmployeeForm
from cafe.ui.common.messages import confirm, run_safely, show_error, show_info


class EmployeeCardDialog(QDialog):
    def __init__(self, ctx: AppContext, actor: User, user_id: int | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._actor = actor
        self._user: User | None = ctx.employees.get_employee(actor, user_id) if user_id else None
        self.changed = False

        self.form = EmployeeForm(ctx.storage, lock_status=True)
        banner = QLabel()
        banner.setWordWrap(True)
        if self._user is None:
            self.setWindowTitle("Новый сотрудник")
            banner.setText("<h3>Новый сотрудник</h3>Заполните все поля карточки, добавьте фотографию и скан договора.")
        else:
            user = self._user
            self.setWindowTitle(f"Карточка сотрудника: {user.full_name}")
            self.form.load(user)
            banner.setText(f"<h3>{user.full_name}</h3>")
            if user.id == actor.id:
                self.form.role.setEnabled(False)
                self.form.role.setToolTip("Собственную роль изменить нельзя.")
            if user.status == EmployeeStatus.FIRED:
                banner.setText(f"<h3>{user.full_name}</h3><span style='color:#c62828'>Сотрудник уволен. "
                               "Карточка доступна только для просмотра.</span>")
                self.form.set_read_only(True)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.form)

        buttons = QDialogButtonBox()
        read_only = self._user is not None and self._user.status == EmployeeStatus.FIRED
        if not read_only:
            save = buttons.addButton("Сохранить", QDialogButtonBox.ButtonRole.AcceptRole)
            save.setDefault(True)
        can_fire = (
            self._user is not None
            and self._user.status == EmployeeStatus.ACTIVE
            and self._user.id != actor.id
        )
        if can_fire:
            fire = QPushButton("Уволить")
            fire.setStyleSheet("color: #c62828;")
            fire.clicked.connect(self._fire)
            buttons.addButton(fire, QDialogButtonBox.ButtonRole.DestructiveRole)
        buttons.addButton("Закрыть", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(banner)
        layout.addWidget(scroll, 1)
        layout.addWidget(buttons)
        self.resize(900, 720)

    def _save(self) -> None:
        self.form.clear_errors()
        try:
            if self._user is None:
                user = self._ctx.employees.create_employee(self._actor, self.form.data())
                message = f"Сотрудник {user.full_name} добавлен."
            else:
                user = self._ctx.employees.update_employee(self._actor, self._user.id, self.form.data())
                message = "Изменения в карточке сохранены."
        except ValidationError as exc:
            self.form.show_errors(exc.field_errors)
            show_error(self, exc)
            return
        except Exception as exc:  # noqa: BLE001
            show_error(self, exc)
            return
        self.changed = True
        show_info(self, message)
        self.accept()

    def _fire(self) -> None:
        assert self._user is not None
        user = self._user
        if not confirm(
            self,
            f"Уволить сотрудника {user.full_name}?\n\n"
            "Сотрудник не сможет войти в систему и будет снят с запланированных смен. "
            "Действие необратимо.",
            title="Увольнение",
            yes_text="Уволить",
        ):
            return
        result = run_safely(self, self._ctx.employees.fire_employee, self._actor, user.id)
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
            QMessageBox.warning(self, "Увольнение", text)
        else:
            show_info(self, text, title="Увольнение")
        self.accept()
