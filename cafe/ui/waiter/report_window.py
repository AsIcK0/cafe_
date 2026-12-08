"""Отдельное окно «Отчёт официанта»: заказы, принятые официантом за смену."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from cafe import APP_NAME
from cafe.bootstrap import AppContext
from cafe.formatting import shift_label
from cafe.models import User
from cafe.services.shift_service import ShiftState
from cafe.ui.common.messages import run_safely
from cafe.ui.common.report_view import ReportView


class WaiterReportWindow(QDialog):
    def __init__(self, ctx: AppContext, user: User, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self.user = user
        self.setWindowTitle(f"{APP_NAME} — Отчёт официанта")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        self.shift_combo = QComboBox()
        self.shift_combo.setMinimumWidth(280)
        build = QPushButton("Сформировать")
        build.clicked.connect(self.build)
        close = QPushButton("Закрыть")
        close.clicked.connect(self.close)

        top = QHBoxLayout()
        top.addWidget(QLabel(f"<b>{user.full_name}</b>. Смена:"))
        top.addWidget(self.shift_combo, 1)
        top.addWidget(build)

        self.view = ReportView()
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.view, 1)
        layout.addLayout(bottom)
        self.resize(1100, 640)

        shifts = run_safely(self, ctx.reports.waiter_shifts, user) or []
        for s in shifts:
            suffix = " (активная)" if ctx.shifts.state(s) == ShiftState.ACTIVE else ""
            self.shift_combo.addItem(shift_label(s) + suffix, s.id)
        if not shifts:
            self.shift_combo.addItem("— вы ещё не работали в сменах —", None)
            build.setEnabled(False)
        else:
            self.build()  # сразу показываем отчёт за последнюю (текущую) смену

    def build(self) -> None:
        shift_id = self.shift_combo.currentData()
        if shift_id is None:
            return
        report = run_safely(self, self.ctx.reports.waiter_report, self.user, shift_id)
        if report is not None:
            self.view.set_report(report)
