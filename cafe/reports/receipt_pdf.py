"""Приходно-кассовый ордер (ПКО) в PDF."""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from cafe.formatting import format_money
from cafe.models import Order
from cafe.reports.fonts import FONT, FONT_BOLD, register_fonts
from cafe.reports.money_words import amount_in_words
from cafe.services.errors import ServiceError

ORGANIZATION = "Кафе"


def receipt_filename(order: Order) -> str:
    receipt = order.receipt
    assert receipt is not None
    return f"ПКО_{receipt.number}_заказ_{order.id}_{receipt.created_at:%d-%m-%Y}.pdf"


def write_receipt_pdf(order: Order, path: Path) -> None:
    receipt = order.receipt
    if receipt is None:
        raise ServiceError("Заказ не оплачен: ПКО отсутствует.")
    register_fonts()
    title = ParagraphStyle("t", fontName=FONT_BOLD, fontSize=15, leading=19, alignment=TA_CENTER)
    sub = ParagraphStyle("s", fontName=FONT, fontSize=9, leading=12, alignment=TA_CENTER,
                         textColor=colors.HexColor("#616161"))
    label = ParagraphStyle("l", fontName=FONT, fontSize=10, leading=13)
    value = ParagraphStyle("v", fontName=FONT_BOLD, fontSize=10, leading=13)
    cell = ParagraphStyle("c", fontName=FONT, fontSize=9, leading=11)
    num = ParagraphStyle("n", fontName=FONT, fontSize=9, leading=11, alignment=TA_RIGHT)
    head = ParagraphStyle("h", fontName=FONT_BOLD, fontSize=9, leading=11)

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"ПКО № {receipt.number}", author=receipt.waiter.full_name)
    story = [
        Paragraph(escape(ORGANIZATION), sub),
        Spacer(1, 2 * mm),
        Paragraph(f"ПРИХОДНЫЙ КАССОВЫЙ ОРДЕР № {receipt.number}", title),
        Spacer(1, 6 * mm),
    ]
    rows = [
        ("Номер ПКО", str(receipt.number)),
        ("Дата и время", f"{receipt.created_at:%d.%m.%Y %H:%M}"),
        ("Номер заказа", f"№ {order.id}"),
        ("Столик", f"№ {order.table.number}"),
        ("Сумма", format_money(receipt.amount_kop)),
        ("Сумма прописью", amount_in_words(receipt.amount_kop)),
        ("Способ оплаты", f"{receipt.payment_method.label} расчёт"),
        ("Официант", receipt.waiter.full_name),
    ]
    info = Table([[Paragraph(escape(k), label), Paragraph(escape(v), value)] for k, v in rows],
                 colWidths=[45 * mm, 129 * mm])
    info.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#bdbdbd")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [info, Spacer(1, 7 * mm), Paragraph("<b>Основание: оплата заказа</b>", label), Spacer(1, 2 * mm)]

    items = [[Paragraph(h, head) for h in ("Блюдо", "Цена", "Кол-во", "Сумма")]]
    for item in order.items:
        items.append([
            Paragraph(escape(item.menu_item.name), cell),
            Paragraph(format_money(item.unit_price_kop), num),
            Paragraph(str(item.quantity), num),
            Paragraph(format_money(item.line_total_kop), num),
        ])
    items.append([Paragraph("<b>Итого</b>", cell), "", "",
                  Paragraph(f"<b>{format_money(order.total_kop)}</b>", num)])
    items_table = Table(items, colWidths=[94 * mm, 28 * mm, 22 * mm, 30 * mm])
    items_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0e0e0")),
        ("GRID", (0, 0), (-1, -2), 0.4, colors.HexColor("#9e9e9e")),
        ("SPAN", (0, -1), (2, -1)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story += [items_table, Spacer(1, 14 * mm)]
    story.append(Paragraph(
        f"Принял: ______________________ / {escape(receipt.waiter.short_name)} /", label))
    doc.build(story)
