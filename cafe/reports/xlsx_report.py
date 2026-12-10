"""Отчёт в XLSX без сторонних библиотек.

XLSX — это ZIP-архив с XML-файлами (формат Office Open XML). Здесь собирается минимальный
корректный набор частей: книга, один лист, стили и свойства документа. Суммы и количества
записываются числами, время — датой Excel, поэтому с ними можно считать в Excel/LibreOffice.
"""
from __future__ import annotations

import zipfile
from datetime import datetime
from pathlib import Path
from html import escape as _html_escape

from cafe.reports.data import ReportData

_WIDTHS = [11, 17, 9, 22, 10, 60, 13, 14, 14, 9]
_HEADER_ROW = 6
_EXCEL_EPOCH = datetime(1899, 12, 30)

# индексы стилей ячеек (cellXfs) из _STYLES
S_DEFAULT, S_BOLD, S_TITLE, S_HEADER, S_CELL, S_CELL_WRAP, S_MONEY, S_DATETIME, S_BOLD_MONEY, S_SECTION = range(10)

_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="2">
<numFmt numFmtId="164" formatCode="#,##0.00 &quot;₽&quot;"/>
<numFmt numFmtId="165" formatCode="DD.MM.YYYY HH:MM"/>
</numFmts>
<fonts count="4">
<font><sz val="11"/><name val="Calibri"/><family val="2"/></font>
<font><b/><sz val="11"/><name val="Calibri"/><family val="2"/></font>
<font><b/><sz val="14"/><name val="Calibri"/><family val="2"/></font>
<font><b/><sz val="12"/><name val="Calibri"/><family val="2"/></font>
</fonts>
<fills count="3">
<fill><patternFill patternType="none"/></fill>
<fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFE0E0E0"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="2">
<border><left/><right/><top/><bottom/><diagonal/></border>
<border><left style="thin"><color rgb="FF9E9E9E"/></left><right style="thin"><color rgb="FF9E9E9E"/></right>\
<top style="thin"><color rgb="FF9E9E9E"/></top><bottom style="thin"><color rgb="FF9E9E9E"/></bottom><diagonal/></border>
</borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="10">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" \
applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1">\
<alignment vertical="top"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1">\
<alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" \
applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" \
applyAlignment="1"><alignment vertical="top"/></xf>
<xf numFmtId="164" fontId="1" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>
<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""

_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
</Types>"""

_ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
</Relationships>"""

_WORKBOOK = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" \
xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="Отчёт" sheetId="1" r:id="rId1"/></sheets>
</workbook>"""

_WORKBOOK_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""


def escape(text: str) -> str:
    """Экранирование текста для XML (&, <, >)."""
    return _html_escape(text, quote=False)


def column_letter(index: int) -> str:
    """1 -> A, 27 -> AA."""
    letters = ""
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def excel_datetime(value: datetime) -> float:
    return (value - _EXCEL_EPOCH).total_seconds() / 86400


class _Sheet:
    def __init__(self) -> None:
        self.rows: dict[int, dict[int, tuple[object, int]]] = {}

    def set(self, row: int, col: int, value: object, style: int = S_DEFAULT) -> None:
        self.rows.setdefault(row, {})[col] = (value, style)

    def _cell(self, row: int, col: int, value: object, style: int) -> str:
        ref = f"{column_letter(col)}{row}"
        s = f' s="{style}"' if style else ""
        if value is None:
            return f'<c r="{ref}"{s}/>'
        if isinstance(value, datetime):
            return f'<c r="{ref}"{s}><v>{excel_datetime(value):.10f}</v></c>'
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return f'<c r="{ref}"{s}><v>{value}</v></c>'
        return f'<c r="{ref}"{s} t="inlineStr"><is><t xml:space="preserve">{escape(str(value))}</t></is></c>'

    def xml(self, widths: list[int], freeze_row: int) -> str:
        cols = "".join(
            f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths, start=1)
        )
        rows = []
        for r in sorted(self.rows):
            cells = "".join(self._cell(r, c, *self.rows[r][c]) for c in sorted(self.rows[r]))
            rows.append(f'<row r="{r}">{cells}</row>')
        top_left = f"A{freeze_row + 1}"
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
            f'<sheetViews><sheetView workbookViewId="0"><pane ySplit="{freeze_row}" topLeftCell="{top_left}" '
            f'activePane="bottomLeft" state="frozen"/><selection pane="bottomLeft" activeCell="{top_left}" '
            f'sqref="{top_left}"/></sheetView></sheetViews>'
            f'<cols>{cols}</cols>'
            f'<sheetData>{"".join(rows)}</sheetData>'
            '<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>'
            '<pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/>'
            '</worksheet>'
        )


def _core_xml(title: str, author: str, created: datetime) -> str:
    stamp = created.strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<dc:title>{escape(title)}</dc:title><dc:creator>{escape(author)}</dc:creator>'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{stamp}</dcterms:created>'
        '</cp:coreProperties>'
    )


def write_xlsx(report: ReportData, path: Path) -> None:
    sheet = _Sheet()
    sheet.set(1, 1, report.title, S_TITLE)
    info = [
        ("Смена:", report.shift),
        ("Дата формирования:", report.generated_at.strftime("%d.%m.%Y %H:%M")),
        ("Сформировал:", report.author),
    ]
    for i, (label, value) in enumerate(info, start=2):
        sheet.set(i, 1, label, S_BOLD)
        sheet.set(i, 3, value)

    for col, caption in enumerate(report.columns, start=1):
        sheet.set(_HEADER_ROW, col, caption, S_HEADER)

    row = _HEADER_ROW
    for r in report.rows:
        row += 1
        values: list[tuple[object, int]] = [
            (r.number, S_CELL), (r.created_at, S_DATETIME), (r.table, S_CELL), (r.waiter, S_CELL),
            (r.guests, S_CELL), (r.composition, S_CELL_WRAP), (r.status, S_CELL), (r.amount_kop / 100, S_MONEY),
        ]
        if report.with_payment:
            values += [(r.payment or "", S_CELL), (r.receipt_number, S_CELL)]
        for col, (value, style) in enumerate(values, start=1):
            sheet.set(row, col, value, style)

    if not report.rows:
        row += 1
        sheet.set(row, 1, "Заказов нет.")

    row += 2
    sheet.set(row, 1, "Итоги", S_SECTION)
    for total in report.totals:
        row += 1
        sheet.set(row, 1, total.label)
        if total.amount_kop is not None:
            sheet.set(row, 8, total.amount_kop / 100, S_BOLD_MONEY)
        elif total.count is not None:
            sheet.set(row, 8, total.count, S_BOLD)
        else:
            sheet.set(row, 8, total.value, S_BOLD)

    worksheet = sheet.xml(_WIDTHS[: len(report.columns)], _HEADER_ROW)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES)
        zf.writestr("_rels/.rels", _ROOT_RELS)
        zf.writestr("docProps/core.xml", _core_xml(report.title, report.author, report.generated_at))
        zf.writestr("xl/workbook.xml", _WORKBOOK)
        zf.writestr("xl/_rels/workbook.xml.rels", _WORKBOOK_RELS)
        zf.writestr("xl/styles.xml", _STYLES)
        zf.writestr("xl/worksheets/sheet1.xml", worksheet)

