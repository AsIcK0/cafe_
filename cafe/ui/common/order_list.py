"""Строки таблиц заказов."""
from __future__ import annotations

from cafe.formatting import format_dt, format_money, order_composition, shift_label
from cafe.models import Order
from cafe.ui.common.tables import STATUS_COLORS, Row

ORDER_HEADERS = ["№", "Создан", "Смена", "Столик", "Официант", "Клиентов", "Состав", "Статус", "Сумма"]
ORDER_COMPOSITION_COLUMN = 6


def order_row(order: Order, bold: bool = False) -> Row:
    return Row(
        order.id,
        [order.id, format_dt(order.created_at), shift_label(order.shift), order.table.number,
         order.waiter.short_name, order.guests_count, order_composition(order), order.status.label,
         format_money(order.total_kop)],
        color=STATUS_COLORS[order.status],
        bold=bold,
    )
