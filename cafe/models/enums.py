"""Перечисления предметной области. В БД хранятся коды, в интерфейсе — русские названия."""
from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    WAITER = "waiter"
    COOK = "cook"

    @property
    def label(self) -> str:
        return _ROLE_LABELS[self]


class EmployeeStatus(StrEnum):
    ACTIVE = "active"
    FIRED = "fired"

    @property
    def label(self) -> str:
        return _EMPLOYEE_STATUS_LABELS[self]


class OrderStatus(StrEnum):
    ACCEPTED = "accepted"
    COOKING = "cooking"
    READY = "ready"
    PAID = "paid"

    @property
    def label(self) -> str:
        return _ORDER_STATUS_LABELS[self]


class PaymentMethod(StrEnum):
    CASH = "cash"
    CARD = "card"

    @property
    def label(self) -> str:
        return _PAYMENT_METHOD_LABELS[self]


_ROLE_LABELS = {Role.ADMIN: "Администратор", Role.WAITER: "Официант", Role.COOK: "Повар"}
_EMPLOYEE_STATUS_LABELS = {EmployeeStatus.ACTIVE: "Работает", EmployeeStatus.FIRED: "Уволен"}
_ORDER_STATUS_LABELS = {
    OrderStatus.ACCEPTED: "Принят",
    OrderStatus.COOKING: "Готовится",
    OrderStatus.READY: "Готов",
    OrderStatus.PAID: "Оплачен",
}
_PAYMENT_METHOD_LABELS = {PaymentMethod.CASH: "Наличный", PaymentMethod.CARD: "Безналичный"}
