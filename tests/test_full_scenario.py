"""Критерий приёмки: полный сценарий от создания сотрудников до отчётов в PDF и XLSX."""
from __future__ import annotations

from datetime import time, timedelta

from openpyxl import load_workbook

from cafe.models import OrderStatus, PaymentMethod, Role
from cafe.reports.export import export_receipt, export_report
from cafe.services.order_service import OrderData, OrderLine
from cafe.services.shift_service import ShiftData, build_shift_times

from tests.conftest import NOW


def test_full_scenario(ctx, clock, make_data, table_ids, menu_ids, tmp_path):
    # 1. Первый запуск: создаётся администратор, он входит в систему
    assert ctx.auth.needs_first_admin()
    ctx.employees.create_first_admin(make_data(login="admin", password="admin123"))
    admin = ctx.auth.login("admin", "admin123")

    # 2. Администратор создаёт сотрудников
    waiter = ctx.employees.create_employee(admin, make_data(login="anna", password="anna123", role=Role.WAITER))
    waiter2 = ctx.employees.create_employee(admin, make_data(login="boris", role=Role.WAITER))
    cook = ctx.employees.create_employee(admin, make_data(login="petr", password="petr123", role=Role.COOK))
    cook2 = ctx.employees.create_employee(admin, make_data(login="vera", role=Role.COOK))

    # 3. Администратор создаёт смену на сегодня и закрепляет столики
    start, end = build_shift_times(NOW.date(), time(10), time(23))
    shift = ctx.shifts.create_shift(admin, ShiftData(
        start, end, [waiter.id, waiter2.id, cook.id, cook2.id],
        {table_ids[0]: waiter.id, table_ids[1]: waiter.id, table_ids[2]: waiter2.id},
    ))
    assert ctx.shifts.get_active_shift().id == shift.id

    # 4. Официант входит и создаёт заказ
    waiter = ctx.auth.login("anna", "anna123")
    order = ctx.orders.create_order(waiter, OrderData(
        table_ids[0], 3, [OrderLine(menu_ids[0], 2), OrderLine(menu_ids[13], 3)]
    ))
    assert order.status == OrderStatus.ACCEPTED

    # 5. Повар видит заказ и готовит его
    cook = ctx.auth.login("petr", "petr123")
    assert [o.id for o in ctx.orders.kitchen_view(cook).orders] == [order.id]
    clock.advance(minutes=3)
    ctx.orders.change_status(cook, order.id, OrderStatus.COOKING)
    clock.advance(minutes=20)
    assert ctx.orders.change_status(cook, order.id, OrderStatus.READY).status == OrderStatus.READY

    # 6. Официант принимает оплату: ПКО + статус «оплачен», ПКО сохраняется в PDF
    clock.advance(minutes=30)
    paid = ctx.payments.pay_order(waiter, order.id, PaymentMethod.CASH)
    assert paid.status == OrderStatus.PAID and paid.receipt.amount_kop == order.total_kop
    assert export_receipt(paid, tmp_path / "pko.pdf").read_bytes().startswith(b"%PDF")
    assert ctx.orders.kitchen_view(cook).orders == []

    # 7. Отчёты в PDF и XLSX: о заказах за смену, о выручке, отчёт официанта
    reports = [
        ctx.reports.orders_report(admin, shift.id),
        ctx.reports.revenue_report(admin),
        ctx.reports.waiter_report(waiter, shift.id),
    ]
    for report in reports:
        assert [r.number for r in report.rows] == [order.id]
        pdf = export_report(report, tmp_path / report.default_filename("pdf"))
        xlsx = export_report(report, tmp_path / report.default_filename("xlsx"))
        assert pdf.read_bytes().startswith(b"%PDF")
        assert load_workbook(xlsx).active["A1"].value == report.title

    revenue = {t.label.split(" (")[0]: t.amount_kop for t in reports[1].totals}
    assert revenue == {"Наличный расчёт": order.total_kop, "Безналичный расчёт": 0, "Итого выручка": order.total_kop}

    # 8. Смена закончилась — заказ остаётся в отчёте и в списке администратора
    clock.set(end + timedelta(minutes=1))
    assert ctx.shifts.get_active_shift() is None
    assert [o.id for o in ctx.orders.list_all_orders(admin, shift_id=shift.id)] == [order.id]
