"""Окно входа по логину и паролю."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from cafe import APP_NAME
from cafe.bootstrap import AppContext
from cafe.services.errors import ServiceError
from cafe.ui.common.messages import show_error


class LoginWindow(QWidget):
    loggedIn = Signal(object)  # User

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setWindowTitle(f"{APP_NAME} — вход")

        title = QLabel("<h2>Кафе</h2>Вход в систему")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.login_edit = QLineEdit()
        self.login_edit.setPlaceholderText("логин")
        self.password_edit = QLineEdit()
        self.password_edit.setPlaceholderText("пароль")
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.error_label = QLabel()
        self.error_label.setStyleSheet("color: #c62828;")
        self.error_label.setWordWrap(True)
        self.login_button = QPushButton("Войти")
        self.login_button.setDefault(True)

        self.login_edit.returnPressed.connect(self.password_edit.setFocus)
        self.password_edit.returnPressed.connect(self.submit)
        self.login_button.clicked.connect(self.submit)

        form = QFormLayout()
        form.addRow("Логин", self.login_edit)
        form.addRow("Пароль", self.password_edit)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.addWidget(title)
        layout.addSpacing(8)
        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addWidget(self.login_button)
        self.setFixedWidth(360)

    def submit(self) -> None:
        self.error_label.clear()
        try:
            user = self._ctx.auth.login(self.login_edit.text(), self.password_edit.text())
        except ServiceError as exc:
            self.error_label.setText(exc.message)
            self.password_edit.clear()
            self.password_edit.setFocus()
            return
        except Exception as exc:  # noqa: BLE001
            show_error(self, exc)
            return
        self.loggedIn.emit(user)
