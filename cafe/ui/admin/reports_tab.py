"""Раздел «Отчёты» администратора."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.formatting import shift_label
from cafe.models import User
from cafe.services.shift_service import ShiftState
from cafe.ui.common import messages
from cafe.ui.common.report_view import ReportView


class ReportsTab(ttk.Frame):
    def __init__(self, parent: tk.Misc, ctx: AppContext, user: User) -> None:
        super().__init__(parent, padding=6)
        self.ctx = ctx
        self.user = user
        self._shift_ids: list[int] = []

        top = ttk.Frame(self)
        top.pack(fill="x")
        orders_box = ttk.LabelFrame(top, text="Отчёт о заказах, полученных от клиентов, за смену", padding=6)
        orders_box.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Label(orders_box, text="Смена:").pack(side="left")
        self.shift_combo = ttk.Combobox(orders_box, state="readonly", width=36)
        self.shift_combo.pack(side="left", padx=6, fill="x", expand=True)
        ttk.Button(orders_box, text="Сформировать", command=self.build_orders_report).pack(side="left")
        revenue_box = ttk.LabelFrame(top, text="Отчёт о выручке за активную смену", padding=6)
        revenue_box.pack(side="left", fill="x")
        ttk.Label(revenue_box, text="Наличный и безналичный расчёт").pack(side="left", padx=(0, 8))
        ttk.Button(revenue_box, text="Сформировать", command=self.build_revenue_report).pack(side="left")

        self.view = ReportView(self)
        self.view.pack(fill="both", expand=True, pady=(8, 0))
        self.refresh()

    def refresh(self) -> None:
        shifts = messages.run_safely(self, self.ctx.reports.report_shifts, self.user)
        if shifts is None:
            return
        current = self.selected_shift_id()
        self._shift_ids = [s.id for s in shifts]
        if shifts:
            self.shift_combo.configure(values=[
                shift_label(s) + (" (активная)" if self.ctx.shifts.state(s) == ShiftState.ACTIVE else "")
                for s in shifts
            ])
            self.shift_combo.current(self._shift_ids.index(current) if current in self._shift_ids else 0)
        else:
            self.shift_combo.configure(values=["— нет начавшихся смен —"])
            self.shift_combo.current(0)

    def selected_shift_id(self) -> int | None:
        index = self.shift_combo.current()
        return self._shift_ids[index] if 0 <= index < len(self._shift_ids) else None

    def build_orders_report(self) -> None:
        shift_id = self.selected_shift_id()
        if shift_id is None:
            return
        report = messages.run_safely(self, self.ctx.reports.orders_report, self.user, shift_id)
        if report is not None:
            self.view.set_report(report)

    def build_revenue_report(self) -> None:
        report = messages.run_safely(self, self.ctx.reports.revenue_report, self.user)
        if report is not None:
            self.view.set_report(report)
