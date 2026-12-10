"""Отчёт в PDF (собственный генератор, шрифт DejaVu Sans)."""
from __future__ import annotations

from pathlib import Path

from cafe.formatting import format_money
from cafe.reports.data import ReportData
from cafe.reports.pdf import Column, PdfDocument

# ширина колонок в долях; «Состав» получает остаток
_COLUMNS = [
    Column("№ заказа", 0.065),
    Column("Время", 0.085),
    Column("Столик", 0.06),
    Column("Официант", 0.12),
    Column("Клиентов", 0.075),
    Column("Состав", 0),
    Column("Статус", 0.085),
    Column("Сумма", 0.09, align="right"),
]
_PAYMENT_COLUMNS = [Column("Расчёт", 0.09), Column("ПКО №", 0.055)]


def build_report_pdf(report: ReportData) -> PdfDocument:
    doc = PdfDocument(landscape=True, margins_mm=(12, 12, 12, 12), title=report.title, author=report.author)
    doc.paragraph(report.title, size=16, bold=True, space_after=6)
    for label, value in (
        ("Смена: ", report.shift),
        ("Дата формирования: ", f"{report.generated_at:%d.%m.%Y %H:%M}"),
        ("Сформировал: ", report.author),
    ):
        doc.paragraph([(label, True), (value, False)], size=10, space_after=0)
    doc.spacer(4)

    columns = _COLUMNS + (_PAYMENT_COLUMNS if report.with_payment else [])
    rows = []
    for r in report.rows:
        row = [r.number, f"{r.created_at:%d.%m %H:%M}", r.table, r.waiter, r.guests, r.composition, r.status,
               format_money(r.amount_kop)]
        if report.with_payment:
            row += [r.payment or "", r.receipt_number or ""]
        rows.append(row)
    doc.table(columns, rows)
    if not report.rows:
        doc.spacer(2)
        doc.paragraph("Заказов нет.")

    doc.spacer(5)
    doc.paragraph("Итоги", size=10, bold=True, space_after=2)
    doc.table(
        [Column("", 0.6), Column("", 0.4, align="right", bold=True)],
        [[t.label, t.value] for t in report.totals],
        size=10, header=False, borders=False, zebra=False, row_lines=True, width=doc.width * 0.5,
    )
    return doc


def write_pdf(report: ReportData, path: Path) -> None:
    build_report_pdf(report).save(path)
