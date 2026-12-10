"""Предпросмотр отчёта с кнопками сохранения в PDF и XLSX."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cafe.formatting import format_money
from cafe.reports.data import ReportData
from cafe.ui.common.save_files import save_report
from cafe.ui.common.widgets import Row, Table

_WIDTHS = [70, 95, 55, 120, 70, 330, 85, 95, 95, 55]


class ReportView(ttk.Frame):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.report: ReportData | None = None
        self.title_label = ttk.Label(self, text="Сформируйте отчёт, чтобы увидеть его здесь.", style="Hint.TLabel")
        self.info_label = ttk.Label(self)
        self.title_label.pack(anchor="w")
        self.info_label.pack(anchor="w", pady=(0, 4))
        self.table_holder = ttk.Frame(self)
        self.table_holder.pack(fill="both", expand=True)
        self.table: Table | None = None
        self.totals = ttk.Frame(self)
        self.totals.pack(anchor="w", pady=(6, 0))
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=(6, 0))
        self.xlsx_button = ttk.Button(buttons, text="Сохранить в XLSX…", command=lambda: self.save("xlsx"))
        self.pdf_button = ttk.Button(buttons, text="Сохранить в PDF…", command=lambda: self.save("pdf"))
        self.xlsx_button.pack(side="right")
        self.pdf_button.pack(side="right", padx=6)
        self.set_report(None)

    def set_report(self, report: ReportData | None) -> None:
        self.report = report
        state = "normal" if report else "disabled"
        self.pdf_button.configure(state=state)
        self.xlsx_button.configure(state=state)
        for child in self.totals.winfo_children():
            child.destroy()
        if report is None:
            return
        self.title_label.configure(text=report.title, style="Title.TLabel")
        self.info_label.configure(text=f"Смена: {report.shift}    Дата формирования: "
                                       f"{report.generated_at:%d.%m.%Y %H:%M}    Сформировал: {report.author}")
        if self.table is not None:
            self.table.destroy()
        columns = [(title, width) + (("e",) if title == "Сумма" else ())
                   for title, width in zip(report.columns, _WIDTHS)]
        self.table = Table(self.table_holder, columns, stretch=5, height=10)
        self.table.pack(fill="both", expand=True)
        rows = []
        for r in report.rows:
            values = [r.number, f"{r.created_at:%d.%m %H:%M}", r.table, r.waiter, r.guests, r.composition,
                      r.status, format_money(r.amount_kop)]
            if report.with_payment:
                values += [r.payment or "", r.receipt_number or ""]
            rows.append(Row(r.number, values))
        self.table.fill(rows)
        row = 0
        if not report.rows:
            ttk.Label(self.totals, text="Заказов нет.", style="Hint.TLabel").grid(row=row, column=0, sticky="w")
            row += 1
        ttk.Label(self.totals, text="Итоги", style="Bold.TLabel").grid(row=row, column=0, sticky="w")
        for total in report.totals:
            row += 1
            ttk.Label(self.totals, text=total.label).grid(row=row, column=0, sticky="w", padx=(0, 24))
            ttk.Label(self.totals, text=total.value, style="Bold.TLabel").grid(row=row, column=1, sticky="e")

    def save(self, fmt: str) -> None:
        if self.report is not None:
            save_report(self, self.report, fmt)
