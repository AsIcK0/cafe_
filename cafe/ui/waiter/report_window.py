"""Отдельное окно «Отчёт официанта»: заказы, принятые официантом за смену."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cafe import APP_NAME
from cafe.bootstrap import AppContext
from cafe.formatting import shift_label
from cafe.models import User
from cafe.services.shift_service import ShiftState
from cafe.ui.common import messages
from cafe.ui.common.report_view import ReportView
from cafe.ui.common.widgets import center, scaled


class WaiterReportWindow(tk.Toplevel):
    """Немодальное окно: официант может продолжать работать с заказами."""

    def __init__(self, parent: tk.Misc, ctx: AppContext, user: User) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self.user = user
        self.title(f"{APP_NAME} — Отчёт официанта")
        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        top = ttk.Frame(body)
        top.pack(fill="x")
        ttk.Label(top, text=f"{user.full_name}. Смена:", style="Bold.TLabel").pack(side="left")
        self.shift_combo = ttk.Combobox(top, state="readonly", width=36)
        self.shift_combo.pack(side="left", padx=6, fill="x", expand=True)
        self.build_button = ttk.Button(top, text="Сформировать", command=self.build)
        self.build_button.pack(side="left")
        self.view = ReportView(body)
        self.view.pack(fill="both", expand=True, pady=(8, 0))
        ttk.Button(body, text="Закрыть", command=self.destroy).pack(anchor="e", pady=(6, 0))
        center(self, scaled(self, 1100), scaled(self, 660))

        shifts = messages.run_safely(self, ctx.reports.waiter_shifts, user) or []
        self._shift_ids = [s.id for s in shifts]
        if shifts:
            self.shift_combo.configure(values=[
                shift_label(s) + (" (активная)" if ctx.shifts.state(s) == ShiftState.ACTIVE else "") for s in shifts
            ])
            self.shift_combo.current(0)
            self.build()  # сразу показываем отчёт за последнюю (текущую) смену
        else:
            self.shift_combo.configure(values=["— вы ещё не работали в сменах —"])
            self.shift_combo.current(0)
            self.build_button.configure(state="disabled")

    def build(self) -> None:
        index = self.shift_combo.current()
        if not 0 <= index < len(self._shift_ids):
            return
        report = messages.run_safely(self, self.ctx.reports.waiter_report, self.user, self._shift_ids[index])
        if report is not None:
            self.view.set_report(report)
