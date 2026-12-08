"""Базовое окно роли: шапка с именем пользователя и кнопкой «Выйти»."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from cafe import APP_NAME
from cafe.bootstrap import AppContext
from cafe.models import User


class RoleWindow(QMainWindow):
    logoutRequested = Signal()

    def __init__(self, ctx: AppContext, user: User, title: str) -> None:
        super().__init__()
        self.ctx = ctx
        self.user = user
        self.setWindowTitle(f"{APP_NAME} — {title}")

        user_label = QLabel(f"<b>{user.full_name}</b> · {user.role.label}")
        self.logout_button = QPushButton("Выйти")
        self.logout_button.clicked.connect(self.logoutRequested.emit)

        header = QHBoxLayout()
        header.addWidget(user_label, 1)
        header.addWidget(self.logout_button)

        central = QWidget()
        self.content_layout = QVBoxLayout(central)
        self.content_layout.addLayout(header)
        self.setCentralWidget(central)
        self.resize(1200, 760)
