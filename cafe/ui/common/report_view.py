"""Предпросмотр отчёта с кнопками сохранения в PDF и XLSX."""
from __future__ import annotations

from html import escape

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from cafe.formatting import format_money
from cafe.reports.data import ReportData
from cafe.ui.common.save_files import save_report
from cafe.ui.common.tables import Row, fill_table, make_table


class ReportView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.report: ReportData | None = None
        self.header = QLabel("<i>Сформируйте отчёт, чтобы увидеть его здесь.</i>")
        self.header.setWordWrap(True)
        self.table = make_table(ReportData.BASE_COLUMNS, stretch_column=5)
        self.totals = QLabel()
        self.totals.setWordWrap(True)
        self.pdf_button = QPushButton("Сохранить в PDF…")
        self.xlsx_button = QPushButton("Сохранить в XLSX…")
        self.pdf_button.clicked.connect(lambda: self._save("pdf"))
        self.xlsx_button.clicked.connect(lambda: self._save("xlsx"))

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.pdf_button)
        buttons.addWidget(self.xlsx_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.header)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.totals)
        layout.addLayout(buttons)
        self.set_report(None)

    def set_report(self, report: ReportData | None) -> None:
        self.report = report
        self.pdf_button.setEnabled(report is not None)
        self.xlsx_button.setEnabled(report is not None)
        if report is None:
            self.table.setRowCount(0)
            self.totals.clear()
            return
        self.header.setText(
            f"<h3>{escape(report.title)}</h3>"
            f"<b>Смена:</b> {escape(report.shift)} &nbsp; "
            f"<b>Дата формирования:</b> {report.generated_at:%d.%m.%Y %H:%M} &nbsp; "
            f"<b>Сформировал:</b> {escape(report.author)}"
        )
        columns = list(report.columns)
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        rows = []
        for r in report.rows:
            values = [r.number, f"{r.created_at:%d.%m %H:%M}", r.table, r.waiter, r.guests, r.composition,
                      r.status, format_money(r.amount_kop)]
            if report.with_payment:
                values += [r.payment or "", r.receipt_number or ""]
            rows.append(Row(r.number, values))
        fill_table(self.table, rows)
        totals = "".join(f"<tr><td>{escape(t.label)}</td><td align='right'><b>{escape(t.value)}</b></td></tr>"
                         for t in report.totals)
        empty = "<p><i>Заказов нет.</i></p>" if not report.rows else ""
        self.totals.setText(f"{empty}<b>Итоги</b><table cellpadding='2'>{totals}</table>")

    def _save(self, fmt: str) -> None:
        if self.report is not None:
            save_report(self, self.report, fmt)
