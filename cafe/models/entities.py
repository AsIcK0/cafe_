"""Сущности предметной области (простые dataclass-объекты, без ORM).

Репозитории читают строки из SQLite и собирают эти объекты вместе со связанными
(состав смены, позиции заказа и т. д.), поэтому сервисы и интерфейс работают
с готовыми объектами и не обращаются к БД.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from cafe.models.enums import EmployeeStatus, OrderStatus, PaymentMethod, Role


@dataclass
class User:
    id: int
    last_name: str
    first_name: str
    middle_name: str | None
    no_middle_name: bool
    birth_date: date
    phone: str
    address: str
    role: Role
    hire_date: date
    login: str
    password_hash: str
    status: EmployeeStatus
    photo_path: str
    contract_path: str
    created_at: datetime

    @property
    def full_name(self) -> str:
        return " ".join(p for p in (self.last_name, self.first_name, self.middle_name) if p)

    @property
    def short_name(self) -> str:
        """Фамилия И. О."""
        result = f"{self.last_name} {self.first_name[:1]}."
        if self.middle_name:
            result += f" {self.middle_name[:1]}."
        return result

    @property
    def is_active(self) -> bool:
        return self.status == EmployeeStatus.ACTIVE


@dataclass
class CafeTable:
    id: int
    number: int
    seats: int


@dataclass
class MenuItem:
    id: int
    name: str
    category: str
    price_kop: int
    is_active: bool = True


@dataclass
class ShiftStaff:
    shift_id: int
    user_id: int
    user: User


@dataclass
class TableAssignment:
    id: int
    shift_id: int
    table_id: int
    waiter_id: int
    table: CafeTable
    waiter: User


@dataclass
class Shift:
    id: int
    start_at: datetime
    end_at: datetime
    created_by_id: int
    created_at: datetime
    staff: list[ShiftStaff] = field(default_factory=list)
    table_assignments: list[TableAssignment] = field(default_factory=list)

    def contains(self, moment: datetime) -> bool:
        return self.start_at <= moment < self.end_at


@dataclass
class OrderItem:
    id: int
    order_id: int
    menu_item_id: int
    quantity: int
    unit_price_kop: int
    menu_item: MenuItem

    @property
    def line_total_kop(self) -> int:
        return self.quantity * self.unit_price_kop


@dataclass
class CashReceipt:
    id: int
    number: int
    order_id: int
    amount_kop: int
    payment_method: PaymentMethod
    waiter_id: int
    created_at: datetime
    waiter: User


@dataclass
class Order:
    """Заказ клиентов. Номер заказа — id."""

    id: int
    shift_id: int
    waiter_id: int
    table_id: int
    guests_count: int
    status: OrderStatus
    created_at: datetime
    updated_at: datetime
    paid_at: datetime | None
    shift: Shift
    waiter: User
    table: CafeTable
    items: list[OrderItem] = field(default_factory=list)
    receipt: CashReceipt | None = None

    @property
    def total_kop(self) -> int:
        return sum(item.line_total_kop for item in self.items)

    @property
    def is_paid(self) -> bool:
        return self.status == OrderStatus.PAID
