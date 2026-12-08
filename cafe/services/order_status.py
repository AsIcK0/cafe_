"""Жизненный цикл заказа: принят → готовится → готов → оплачен."""
from __future__ import annotations

from cafe.models import OrderStatus, Role

# Разрешённые переходы и роль, которая их выполняет.
# Создание заказа (статус «принят») — официант; оплата — только через ПКО (сервис оплаты).
TRANSITIONS: dict[tuple[OrderStatus, OrderStatus], Role] = {
    (OrderStatus.ACCEPTED, OrderStatus.COOKING): Role.COOK,
    (OrderStatus.COOKING, OrderStatus.READY): Role.COOK,
    (OrderStatus.READY, OrderStatus.PAID): Role.WAITER,
}

# Переходы, которые выполняются через смену статуса в карточке (кроме оплаты).
KITCHEN_TRANSITIONS = {
    (src, dst) for (src, dst), role in TRANSITIONS.items() if role == Role.COOK
}

KITCHEN_ACTION_LABELS = {
    OrderStatus.COOKING: "Начать готовить",
    OrderStatus.READY: "Готово",
}


def next_kitchen_status(status: OrderStatus) -> OrderStatus | None:
    for src, dst in KITCHEN_TRANSITIONS:
        if src == status:
            return dst
    return None


def is_allowed(src: OrderStatus, dst: OrderStatus, role: Role) -> bool:
    return TRANSITIONS.get((src, dst)) == role
