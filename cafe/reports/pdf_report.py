"""Отчёт в PDF (reportlab, шрифт DejaVu Sans)."""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from cafe.formatting import format_money
from cafe.reports.data import ReportData
from cafe.reports.fonts import FONT, FONT_BOLD, register_fonts

_PAGE = landscape(A4)
_MARGIN = 12 * mm


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "title": ParagraphStyle("title", fontName=FONT_BOLD, fontSize=16, leading=20, spaceAfter=6),
        "info": ParagraphStyle("info", fontName=FONT, fontSize=10, leading=13),
        "cell": ParagraphStyle("cell", fontName=FONT, fontSize=8.5, leading=10.5),
        "head": ParagraphStyle("head", fontName=FONT_BOLD, fontSize=8.5, leading=10.5),
        "num": ParagraphStyle("num", fontName=FONT, fontSize=8.5, leading=10.5, alignment=TA_RIGHT),
        "total_label": ParagraphStyle("total_label", fontName=FONT, fontSize=10, leading=13),
        "total_value": ParagraphStyle("total_value", fontName=FONT_BOLD, fontSize=10, leading=13,
                                      alignment=TA_RIGHT),
    }


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont(FONT, 8)
    canvas.drawRightString(_PAGE[0] - _MARGIN, 7 * mm, f"Стр. {doc.page}")
    canvas.restoreState()


def write_pdf(report: ReportData, path: Path) -> None:
    register_fonts()
    st = _styles()
    doc = SimpleDocTemplate(
        str(path), pagesize=_PAGE, leftMargin=_MARGIN, rightMargin=_MARGIN,
        topMargin=_MARGIN, bottomMargin=_MARGIN, title=report.title, author=report.author,
    )
    story = [
        Paragraph(escape(report.title), st["title"]),
        Paragraph(f"<b>Смена:</b> {escape(report.shift)}", st["info"]),
        Paragraph(f"<b>Дата формирования:</b> {report.generated_at:%d.%m.%Y %H:%M}", st["info"]),
        Paragraph(f"<b>Сформировал:</b> {escape(report.author)}", st["info"]),
        Spacer(1, 5 * mm),
    ]

    header = [Paragraph(escape(c), st["head"]) for c in report.columns]
    data = [header]
    for r in report.rows:
        cells = [
            Paragraph(str(r.number), st["cell"]),
            Paragraph(f"{r.created_at:%d.%m %H:%M}", st["cell"]),
            Paragraph(str(r.table), st["cell"]),
            Paragraph(escape(r.waiter), st["cell"]),
            Paragraph(str(r.guests), st["cell"]),
            Paragraph(escape(r.composition), st["cell"]),
            Paragraph(escape(r.status), st["cell"]),
            Paragraph(format_money(r.amount_kop), st["num"]),
        ]
        if report.with_payment:
            cells += [Paragraph(escape(r.payment or ""), st["cell"]),
                      Paragraph(str(r.receipt_number or ""), st["cell"])]
        data.append(cells)

    width = _PAGE[0] - 2 * _MARGIN
    fixed = [17, 25, 17, 34, 23, 0, 22, 26] + ([29, 15] if report.with_payment else [])
    fixed_mm = [w * mm for w in fixed]
    fixed_mm[5] = width - sum(fixed_mm)  # «Состав» занимает оставшееся место
    table = Table(data, colWidths=fixed_mm, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0e0e0")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9e9e9e")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f7f7")]),
    ]))
    story.append(table)
    if not report.rows:
        story += [Spacer(1, 3 * mm), Paragraph("Заказов нет.", st["info"])]

    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("<b>Итоги</b>", st["info"]))
    totals = Table(
        [[Paragraph(escape(t.label), st["total_label"]), Paragraph(escape(t.value), st["total_value"])]
         for t in report.totals],
        colWidths=[90 * mm, 50 * mm], hAlign="LEFT",
    )
    totals.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#bdbdbd")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(totals)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
