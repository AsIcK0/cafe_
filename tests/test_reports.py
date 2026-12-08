"""Отчёты: данные, PDF и XLSX, ПКО в PDF, сумма прописью."""
from __future__ import annotations

from datetime import timedelta

import pytest
from openpyxl import load_workbook

from cafe.models import OrderStatus, PaymentMethod
from cafe.reports.export import export_receipt, export_report
from cafe.reports.money_words import amount_in_words
from cafe.services.errors import BusinessRuleError, PermissionDenied, ServiceError

from tests.conftest import NOW


@pytest.fixture
def scene(ctx, staff, make_shift, table_ids, insert_order):
    """Активная смена: 4 заказа, из них 2 оплачены (наличные и карта)."""
    shift = make_shift()
    w1, w2 = staff.waiters[:2]
    ids = {
        "w1_cash": insert_order(shift, w1, table_ids[0], OrderStatus.READY),
        "w1_open": insert_order(shift, w1, table_ids[1], OrderStatus.COOKING),
        "w2_card": insert_order(shift, w2, table_ids[2], OrderStatus.READY),
        "w2_open": insert_order(shift, w2, table_ids[3]),
    }
    ctx.payments.pay_order(w1, ids["w1_cash"], PaymentMethod.CASH)
    ctx.payments.pay_order(w2, ids["w2_card"], PaymentMethod.CARD)
    return shift, ids


def _totals(report) -> dict[str, str]:
    return {t.label: t.value for t in report.totals}


def _amount(ctx, admin, order_id) -> int:
    return ctx.orders.get_order(admin, order_id).total_kop


# ---------------------------------------------------------------- данные

def test_orders_report(ctx, admin, scene):
    shift, ids = scene
    report = ctx.reports.orders_report(admin, shift.id)
    assert report.title == "Отчёт о заказах за смену"
    assert report.author == admin.full_name
    assert report.generated_at == NOW
    assert [r.number for r in report.rows] == list(ids.values())
    total = sum(_amount(ctx, admin, i) for i in ids.values())
    t = {x.label: x for x in report.totals}
    assert t["Всего заказов"].count == 4
    assert t["Итого по всем заказам"].amount_kop == total
    assert t["Заказов в статусе «Оплачен»"].count == 2


def test_revenue_report(ctx, admin, scene):
    _, ids = scene
    report = ctx.reports.revenue_report(admin)
    assert report.with_payment
    assert {r.number for r in report.rows} == {ids["w1_cash"], ids["w2_card"]}
    t = {x.label.split(" (")[0]: x for x in report.totals}
    cash, card = _amount(ctx, admin, ids["w1_cash"]), _amount(ctx, admin, ids["w2_card"])
    assert t["Наличный расчёт"].amount_kop == cash
    assert t["Безналичный расчёт"].amount_kop == card
    assert t["Итого выручка"].amount_kop == cash + card
    assert {r.payment for r in report.rows} == {"Наличный", "Безналичный"}


def test_revenue_report_needs_active_shift(ctx, clock, admin, scene):
    clock.set(NOW + timedelta(days=1))
    with pytest.raises(BusinessRuleError, match="нет активной смены"):
        ctx.reports.revenue_report(admin)


def test_waiter_report_only_own_orders(ctx, staff, scene):
    shift, ids = scene
    w1 = staff.waiters[0]
    assert [s.id for s in ctx.reports.waiter_shifts(w1)] == [shift.id]
    report = ctx.reports.waiter_report(w1, shift.id)
    assert report.title == "Отчёт официанта"
    assert {r.number for r in report.rows} == {ids["w1_cash"], ids["w1_open"]}
    assert report.author == w1.full_name


def test_report_permissions(ctx, admin, staff, scene):
    shift, _ = scene
    with pytest.raises(PermissionDenied):
        ctx.reports.orders_report(staff.waiters[0], shift.id)
    with pytest.raises(PermissionDenied):
        ctx.reports.revenue_report(staff.cooks[0])
    with pytest.raises(PermissionDenied):
        ctx.reports.waiter_report(admin, shift.id)


def test_future_shifts_not_offered_for_reports(ctx, admin, make_shift):
    make_shift(day=NOW.date() + timedelta(days=1))
    assert ctx.reports.report_shifts(admin) == []


# ---------------------------------------------------------------- файлы

@pytest.mark.parametrize("kind", ["orders", "revenue", "waiter"])
def test_reports_export_to_pdf_and_xlsx(ctx, admin, staff, scene, tmp_path, kind):
    shift, _ = scene
    report = {
        "orders": lambda: ctx.reports.orders_report(admin, shift.id),
        "revenue": lambda: ctx.reports.revenue_report(admin),
        "waiter": lambda: ctx.reports.waiter_report(staff.waiters[0], shift.id),
    }[kind]()

    pdf = export_report(report, tmp_path / report.default_filename("pdf"))
    data = pdf.read_bytes()
    assert data.startswith(b"%PDF")
    assert b"DejaVuSans" in data  # кириллический шрифт встроен в документ

    xlsx = export_report(report, tmp_path / report.default_filename("xlsx"))
    ws = load_workbook(xlsx).active
    assert ws["A1"].value == report.title
    assert ws["C2"].value == report.shift
    assert ws["C4"].value == report.author
    assert [ws.cell(row=6, column=c).value for c in range(1, len(report.columns) + 1)] == list(report.columns)
    assert ws.cell(row=7, column=1).value == report.rows[0].number
    assert ws.cell(row=7, column=8).value == pytest.approx(report.rows[0].amount_kop / 100)
    assert ws.cell(row=7, column=6).value == report.rows[0].composition  # состав по-русски


def test_empty_report_exports(ctx, admin, make_shift, tmp_path):
    shift = make_shift()
    report = ctx.reports.orders_report(admin, shift.id)
    assert report.rows == []
    assert export_report(report, tmp_path / "empty.pdf").stat().st_size > 0
    assert export_report(report, tmp_path / "empty.xlsx").stat().st_size > 0


def test_unknown_format_rejected(ctx, admin, scene, tmp_path):
    report = ctx.reports.orders_report(admin, scene[0].id)
    with pytest.raises(ServiceError, match="PDF и XLSX"):
        export_report(report, tmp_path / "report.docx")


def test_receipt_pdf(ctx, staff, scene, tmp_path):
    _, ids = scene
    order = ctx.orders.get_order(staff.waiters[0], ids["w1_cash"])
    path = export_receipt(order, tmp_path / "pko")
    assert path.suffix == ".pdf"
    data = path.read_bytes()
    assert data.startswith(b"%PDF") and b"DejaVuSans" in data


def test_receipt_pdf_requires_payment(ctx, staff, scene, tmp_path):
    _, ids = scene
    order = ctx.orders.get_order(staff.waiters[0], ids["w1_open"])
    with pytest.raises(ServiceError, match="не оплачен"):
        export_receipt(order, tmp_path / "pko.pdf")


def test_default_filename():
    from datetime import datetime

    from cafe.reports.data import ReportData

    r = ReportData("Отчёт о выручке", "s", datetime(2026, 12, 8, 18, 30), "a")
    assert r.default_filename("pdf") == "Отчёт_о_выручке_08-12-2026_1830.pdf"


@pytest.mark.parametrize(
    ("kop", "words"),
    [
        (0, "Ноль рублей 00 копеек"),
        (100, "Один рубль 00 копеек"),
        (2205, "Двадцать два рубля 05 копеек"),
        (1101, "Одиннадцать рублей 01 копейка"),
        (120000, "Одна тысяча двести рублей 00 копеек"),
        (234500, "Две тысячи триста сорок пять рублей 00 копеек"),
        (1_000_000_00, "Один миллион рублей 00 копеек"),
        (5_011_000_12, "Пять миллионов одиннадцать тысяч рублей 12 копеек"),
    ],
)
def test_amount_in_words(kop, words):
    assert amount_in_words(kop) == words
