"""Приходно-кассовый ордер (ПКО) в PDF."""
from __future__ import annotations

from pathlib import Path

from cafe.formatting import format_money
from cafe.models import Order
from cafe.reports.money_words import amount_in_words
from cafe.reports.pdf import GREY_TEXT, Column, PdfDocument
from cafe.services.errors import ServiceError

ORGANIZATION = "Кафе"


def receipt_filename(order: Order) -> str:
    receipt = order.receipt
    assert receipt is not None
    return f"ПКО_{receipt.number}_заказ_{order.id}_{receipt.created_at:%d-%m-%Y}.pdf"


def build_receipt_pdf(order: Order) -> PdfDocument:
    receipt = order.receipt
    if receipt is None:
        raise ServiceError("Заказ не оплачен: ПКО отсутствует.")
    doc = PdfDocument(margins_mm=(18, 16, 18, 16), title=f"ПКО № {receipt.number}", author=receipt.waiter.full_name)
    doc.paragraph(ORGANIZATION, size=9, align="center", color=GREY_TEXT)
    doc.spacer(1)
    doc.paragraph(f"ПРИХОДНЫЙ КАССОВЫЙ ОРДЕР № {receipt.number}", size=15, bold=True, align="center")
    doc.spacer(5)
    info = [
        ("Номер ПКО", str(receipt.number)),
        ("Дата и время", f"{receipt.created_at:%d.%m.%Y %H:%M}"),
        ("Номер заказа", f"№ {order.id}"),
        ("Столик", f"№ {order.table.number}"),
        ("Сумма", format_money(receipt.amount_kop)),
        ("Сумма прописью", amount_in_words(receipt.amount_kop)),
        ("Способ оплаты", f"{receipt.payment_method.label} расчёт"),
        ("Официант", receipt.waiter.full_name),
    ]
    doc.table([Column("", 0.27), Column("", 0, bold=True)], [list(r) for r in info],
              size=10, padding=4, header=False, borders=False, zebra=False, row_lines=True)
    doc.spacer(6)
    doc.paragraph("Основание: оплата заказа", size=10, bold=True)
    items = [[i.menu_item.name, format_money(i.unit_price_kop), i.quantity, format_money(i.line_total_kop)]
             for i in order.items]
    items.append(["Итого", "", "", format_money(order.total_kop)])
    doc.table(
        [Column("Блюдо", 0), Column("Цена", 0.16, align="right"), Column("Кол-во", 0.12, align="right"),
         Column("Сумма", 0.17, align="right")],
        items, size=9, zebra=False, bold_rows={len(items) - 1},
    )
    doc.spacer(14)
    doc.paragraph(f"Принял: ______________________ / {receipt.waiter.short_name} /", size=10)
    return doc


def write_receipt_pdf(order: Order, path: Path) -> None:
    build_receipt_pdf(order).save(path)
