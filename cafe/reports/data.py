"""Данные отчёта, не зависящие от формата (PDF / XLSX / предпросмотр)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ReportRow:
    number: int
    created_at: datetime
    table: int
    waiter: str
    guests: int
    composition: str
    status: str
    amount_kop: int
    payment: str | None = None        # способ оплаты (для отчёта о выручке)
    receipt_number: int | None = None


@dataclass
class ReportTotal:
    label: str
    value: str
    amount_kop: int | None = None     # для XLSX: числовое значение суммы
    count: int | None = None          # для XLSX: числовое значение количества


@dataclass
class ReportData:
    title: str
    shift: str
    generated_at: datetime
    author: str
    rows: list[ReportRow] = field(default_factory=list)
    totals: list[ReportTotal] = field(default_factory=list)
    with_payment: bool = False

    BASE_COLUMNS = ("№ заказа", "Время", "Столик", "Официант", "Клиентов", "Состав", "Статус", "Сумма")
    PAYMENT_COLUMNS = ("Расчёт", "ПКО №")

    @property
    def columns(self) -> tuple[str, ...]:
        return self.BASE_COLUMNS + (self.PAYMENT_COLUMNS if self.with_payment else ())

    def default_filename(self, extension: str) -> str:
        """Имя файла по умолчанию: «Отчёт_о_выручке_08-12-2026_1830.pdf»."""
        name = re.sub(r"[^\w\-]+", "_", self.title, flags=re.UNICODE).strip("_")
        return f"{name}_{self.generated_at:%d-%m-%Y_%H%M}.{extension.lstrip('.')}"
