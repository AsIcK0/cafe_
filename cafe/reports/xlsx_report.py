"""Отчёт в XLSX (openpyxl). Суммы и количества записываются числами."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from cafe.reports.data import ReportData

MONEY_FORMAT = '#,##0.00 "₽"'
_THIN = Side(style="thin", color="9E9E9E")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_WIDTHS = [11, 17, 9, 22, 10, 60, 13, 14, 14, 9]


def write_xlsx(report: ReportData, path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Отчёт"

    ws["A1"] = report.title
    ws["A1"].font = Font(size=14, bold=True)
    info = [
        ("Смена:", report.shift),
        ("Дата формирования:", report.generated_at.strftime("%d.%m.%Y %H:%M")),
        ("Сформировал:", report.author),
    ]
    for i, (label, value) in enumerate(info, start=2):
        ws.cell(row=i, column=1, value=label).font = Font(bold=True)
        ws.cell(row=i, column=3, value=value)

    header_row = 6
    for col, caption in enumerate(report.columns, start=1):
        cell = ws.cell(row=header_row, column=col, value=caption)
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="E0E0E0")
        cell.border = _BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    row = header_row
    for r in report.rows:
        row += 1
        values = [r.number, r.created_at, r.table, r.waiter, r.guests, r.composition, r.status,
                  r.amount_kop / 100]
        if report.with_payment:
            values += [r.payment, r.receipt_number]
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.border = _BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=(col == 6))
        ws.cell(row=row, column=2).number_format = "DD.MM.YYYY HH:MM"
        ws.cell(row=row, column=8).number_format = MONEY_FORMAT

    if not report.rows:
        row += 1
        ws.cell(row=row, column=1, value="Заказов нет.")

    row += 2
    ws.cell(row=row, column=1, value="Итоги").font = Font(bold=True, size=12)
    for total in report.totals:
        row += 1
        ws.cell(row=row, column=1, value=total.label)
        if total.amount_kop is not None:
            cell = ws.cell(row=row, column=8, value=total.amount_kop / 100)
            cell.number_format = MONEY_FORMAT
        elif total.count is not None:
            cell = ws.cell(row=row, column=8, value=total.count)
        else:
            cell = ws.cell(row=row, column=8, value=total.value)
        cell.font = Font(bold=True)

    for col, width in enumerate(_WIDTHS[: len(report.columns)], start=1):
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.properties.creator = report.author
    wb.properties.title = report.title
    wb.save(path)
