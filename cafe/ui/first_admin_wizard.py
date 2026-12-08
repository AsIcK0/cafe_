"""Создание учётной записи администратора при первом запуске с пустой БД."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from cafe import APP_NAME
from cafe.bootstrap import AppContext
from cafe.models import Role, User
from cafe.services.errors import ValidationError
from cafe.ui.common.employee_form import EmployeeForm
from cafe.ui.common.messages import show_error, show_info


class FirstAdminDialog(QDialog):
    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.created_user: User | None = None
        self.setWindowTitle(f"{APP_NAME} — первый запуск")

        intro = QLabel(
            "<h3>Первый запуск</h3>"
            "В базе данных ещё нет сотрудников. Заполните карточку администратора — "
            "с этой учётной записью вы войдёте в систему и добавите остальных сотрудников."
        )
        intro.setWordWrap(True)

        self.form = EmployeeForm(ctx.storage, fixed_role=Role.ADMIN, lock_status=True)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.form)

        buttons = QDialogButtonBox()
        self.create_button = buttons.addButton("Создать администратора", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Отмена", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self._create)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(scroll, 1)
        layout.addWidget(buttons)
        self.resize(860, 680)

    def _create(self) -> None:
        self.form.clear_errors()
        try:
            self.created_user = self._ctx.employees.create_first_admin(self.form.data())
        except ValidationError as exc:
            self.form.show_errors(exc.field_errors)
            show_error(self, exc)
            return
        except Exception as exc:  # noqa: BLE001
            show_error(self, exc)
            return
        show_info(self, "Администратор создан. Войдите в систему с указанным логином и паролем.")
        self.accept()
