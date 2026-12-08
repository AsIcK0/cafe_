"""Подготовка данных отчётов: о заказах за смену, о выручке, отчёт официанта."""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session

from cafe.db import SessionFactory
from cafe.formatting import format_money, order_composition, plural, shift_label
from cafe.models import Order, OrderStatus, PaymentMethod, Shift, User
from cafe.reports.data import ReportData, ReportRow, ReportTotal
from cafe.repositories import OrderRepository, ShiftRepository
from cafe.services.clock import Clock
from cafe.services.errors import BusinessRuleError, NotFoundError
from cafe.services.permissions import Action, require

ORDERS_REPORT_TITLE = "Отчёт о заказах за смену"
REVENUE_REPORT_TITLE = "Отчёт о выручке"
WAITER_REPORT_TITLE = "Отчёт официанта"


def _row(order: Order, with_payment: bool = False) -> ReportRow:
    receipt = order.receipt
    return ReportRow(
        number=order.id,
        created_at=order.created_at,
        table=order.table.number,
        waiter=order.waiter.short_name,
        guests=order.guests_count,
        composition=order_composition(order),
        status=order.status.label,
        amount_kop=order.total_kop,
        payment=receipt.payment_method.label if with_payment and receipt else None,
        receipt_number=receipt.number if with_payment and receipt else None,
    )


def _order_totals(orders: list[Order]) -> list[ReportTotal]:
    paid = [o for o in orders if o.status == OrderStatus.PAID]
    unpaid = [o for o in orders if o.status != OrderStatus.PAID]
    paid_sum = sum(o.total_kop for o in paid)
    unpaid_sum = sum(o.total_kop for o in unpaid)
    guests = sum(o.guests_count for o in orders)
    totals = [
        ReportTotal("Всего заказов", str(len(orders)), count=len(orders)),
        ReportTotal("Обслужено клиентов", str(guests), count=guests),
    ]
    for status in OrderStatus:
        n = sum(1 for o in orders if o.status == status)
        totals.append(ReportTotal(f"Заказов в статусе «{status.label}»", str(n), count=n))
    totals += [
        ReportTotal("Сумма оплаченных заказов", format_money(paid_sum), amount_kop=paid_sum),
        ReportTotal("Сумма неоплаченных заказов", format_money(unpaid_sum), amount_kop=unpaid_sum),
        ReportTotal("Итого по всем заказам", format_money(paid_sum + unpaid_sum), amount_kop=paid_sum + unpaid_sum),
    ]
    return totals


class ReportService:
    def __init__(self, session_factory: SessionFactory, clock: Clock) -> None:
        self._sf = session_factory
        self._clock = clock

    # ------------------------------------------------------------------ администратор

    def report_shifts(self, actor: User) -> list[Shift]:
        """Смены, по которым можно сформировать отчёт (уже начавшиеся)."""
        with self._sf() as session:
            require(session, actor, Action.ADMIN_REPORTS)
            now = self._clock.now()
            return [s for s in ShiftRepository(session).list_all() if s.start_at <= now]

    def orders_report(self, actor: User, shift_id: int) -> ReportData:
        """Все заказы, полученные от клиентов за выбранную смену."""
        with self._sf() as session:
            admin = require(session, actor, Action.ADMIN_REPORTS)
            shift = self._shift(session, shift_id)
            orders = self._sorted(OrderRepository(session).list(shift_id=shift.id))
            return ReportData(
                title=ORDERS_REPORT_TITLE,
                shift=shift_label(shift),
                generated_at=self._clock.now(),
                author=admin.full_name,
                rows=[_row(o) for o in orders],
                totals=_order_totals(orders),
            )

    def revenue_report(self, actor: User) -> ReportData:
        """Оплаченные заказы активной смены с разбивкой на наличный и безналичный расчёт."""
        with self._sf() as session:
            admin = require(session, actor, Action.ADMIN_REPORTS)
            shift = ShiftRepository(session).find_active(self._clock.now())
            if shift is None:
                raise BusinessRuleError("Сейчас нет активной смены — отчёт о выручке сформировать нельзя.")
            orders = self._sorted(OrderRepository(session).list(shift_id=shift.id, statuses=[OrderStatus.PAID]))
            by_method = {m: [o for o in orders if o.receipt and o.receipt.payment_method == m] for m in PaymentMethod}
            totals: list[ReportTotal] = []
            for method in PaymentMethod:
                group = by_method[method]
                amount = sum(o.receipt.amount_kop for o in group)
                totals.append(ReportTotal(
                    f"{method.label} расчёт ({plural(len(group), 'заказ', 'заказа', 'заказов')})",
                    format_money(amount), amount_kop=amount,
                ))
            total = sum(o.receipt.amount_kop for o in orders if o.receipt)
            totals.append(ReportTotal("Итого выручка", format_money(total), amount_kop=total))
            return ReportData(
                title=REVENUE_REPORT_TITLE,
                shift=shift_label(shift) + " (активная)",
                generated_at=self._clock.now(),
                author=admin.full_name,
                rows=[_row(o, with_payment=True) for o in orders],
                totals=totals,
                with_payment=True,
            )

    # ------------------------------------------------------------------ официант

    def waiter_shifts(self, actor: User) -> list[Shift]:
        """Начавшиеся смены, в которых работал официант (текущая — первой)."""
        with self._sf() as session:
            waiter = require(session, actor, Action.WAITER_REPORT)
            return ShiftRepository(session).started_for_user(waiter.id, self._clock.now())

    def waiter_report(self, actor: User, shift_id: int) -> ReportData:
        """Заказы, принятые официантом за смену."""
        with self._sf() as session:
            waiter = require(session, actor, Action.WAITER_REPORT)
            shift = self._shift(session, shift_id)
            orders = self._sorted(OrderRepository(session).list(shift_id=shift.id, waiter_id=waiter.id))
            return ReportData(
                title=WAITER_REPORT_TITLE,
                shift=shift_label(shift),
                generated_at=self._clock.now(),
                author=waiter.full_name,
                rows=[_row(o) for o in orders],
                totals=_order_totals(orders),
            )

    # ------------------------------------------------------------------ внутреннее

    @staticmethod
    def _shift(session: Session, shift_id: int) -> Shift:
        shift = ShiftRepository(session).get(shift_id)
        if shift is None:
            raise NotFoundError("Смена не найдена.")
        return shift

    @staticmethod
    def _sorted(orders: Iterable[Order]) -> list[Order]:
        return sorted(orders, key=lambda o: (o.created_at, o.id))
