"""Интерфейс на tkinter: поля файлов (drag-and-drop и «Добавить»), карточка сотрудника,
сценарии ролей, кириллица в PDF, запуск приложения."""
from __future__ import annotations

import sys
import tkinter as tk
from datetime import timedelta
from pathlib import Path

import pytest

from cafe.models import OrderStatus, PaymentMethod, Role
from cafe.services.file_storage import FileKind
from cafe.ui.common import file_drop_field as fdf_module
from cafe.ui.common import messages
from cafe.ui.common import save_files as save_module
from cafe.ui.common.file_drop_field import FileDropField
from cafe.ui.common.widgets import setup_style

from tests.conftest import NOW


@pytest.fixture(scope="module")
def root():
    window = tk.Tk()
    window.withdraw()
    setup_style(window)
    yield window
    window.destroy()


@pytest.fixture
def shown(monkeypatch):
    """Перехватывает окна сообщений; подтверждения отвечают «да»."""
    log: list[tuple[str, str]] = []
    monkeypatch.setattr(messages.messagebox, "showwarning", lambda t, x, **k: log.append(("warn", x)))
    monkeypatch.setattr(messages.messagebox, "showinfo", lambda t, x, **k: log.append(("info", x)))
    monkeypatch.setattr(messages.messagebox, "askyesno", lambda t, x, **k: log.append(("ask", x)) or True)
    return log


def choose_in_dialog(monkeypatch, path: Path) -> None:
    monkeypatch.setattr(fdf_module.filedialog, "askopenfilename", lambda **k: str(path))


# ---------------------------------------------------------------- поле файла

def test_photo_drop_png(root, files, shown):
    field = FileDropField(root, FileKind.PHOTO)
    field.handle_drop([files.photo_png])
    assert field.new_file() == files.photo_png and shown == []


def test_photo_drop_rejects_pdf(root, files, shown):
    field = FileDropField(root, FileKind.PHOTO)
    field.handle_drop([files.contract])
    assert field.new_file() is None
    assert "недопустимый формат" in shown[-1][1]


def test_photo_drop_uppercase_extension(root, files, shown):
    upper = files.dir / "IMG_0001.JPG"
    upper.write_bytes(files.photo.read_bytes())
    field = FileDropField(root, FileKind.PHOTO)
    field.handle_drop([upper])
    assert field.new_file() == upper


def test_photo_add_button(root, files, shown, monkeypatch):
    field = FileDropField(root, FileKind.PHOTO)
    assert field.add_button.cget("text") == "Добавить"
    choose_in_dialog(monkeypatch, files.photo)
    field.add_button.invoke()
    assert field.new_file() == files.photo


def test_photo_add_button_rejects_broken_file(root, files, shown, monkeypatch):
    fake = files.dir / "fake.jpg"
    fake.write_bytes(b"not a jpeg")
    field = FileDropField(root, FileKind.PHOTO)
    choose_in_dialog(monkeypatch, fake)
    field.add_button.invoke()
    assert field.new_file() is None
    assert "не соответствует формату" in shown[-1][1]


@pytest.mark.parametrize("name", ["contract", "photo", "photo_png"])
def test_contract_drop(root, files, shown, name):
    field = FileDropField(root, FileKind.CONTRACT)
    field.handle_drop([getattr(files, name)])
    assert field.new_file() == getattr(files, name)


def test_contract_add_button(root, files, shown, monkeypatch):
    field = FileDropField(root, FileKind.CONTRACT)
    choose_in_dialog(monkeypatch, files.contract)
    field.add_button.invoke()
    assert field.new_file() == files.contract


def test_contract_drop_rejects_other_formats(root, files, shown):
    doc = files.dir / "contract.docx"
    doc.write_bytes(b"PK\x03\x04")
    field = FileDropField(root, FileKind.CONTRACT)
    field.handle_drop([doc])
    assert field.new_file() is None


@pytest.mark.skipif(sys.platform != "win32", reason="системное сообщение WM_DROPFILES есть только в Windows")
@pytest.mark.parametrize("target", ["box", "preview"])
def test_windows_drop_message_reaches_field(root, files, shown, target):
    """Отправляем полю настоящее сообщение Windows о брошенных файлах (как при перетаскивании из проводника)."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32")
    user32 = ctypes.WinDLL("user32")
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.SendMessageW.restype = ctypes.c_ssize_t
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

    window = tk.Toplevel(root)
    window.geometry("+-3000+-3000")  # окно открыто, но за пределами экрана
    field = FileDropField(window, FileKind.PHOTO)
    field.pack()
    window.update()
    payload = (str(files.photo_png) + "\0\0").encode("utf-16-le")
    handle = kernel32.GlobalAlloc(0x0042, 20 + len(payload))
    pointer = kernel32.GlobalLock(handle)
    ctypes.memmove(pointer, (ctypes.c_uint32 * 5)(20, 0, 0, 0, 1), 20)  # DROPFILES, пути в UTF-16
    ctypes.memmove(pointer + 20, payload, len(payload))
    kernel32.GlobalUnlock(handle)
    widget = field.box if target == "box" else field.preview
    user32.SendMessageW(widget.winfo_id(), 0x0233, handle, 0)  # WM_DROPFILES
    window.update()
    assert field.new_file() == files.photo_png
    window.destroy()


# ---------------------------------------------------------------- карточка сотрудника

def test_employee_card_saved_with_dropped_and_added_files(root, ctx, admin, files, shown, monkeypatch):
    from cafe.ui.admin.employee_card import EmployeeCardDialog

    dialog = EmployeeCardDialog(root, ctx, admin, None)
    form = dialog.form
    for entry, value in ((form.last_name, "Сидорова"), (form.first_name, "Мария"), (form.phone, "+7 901 234-56-78"),
                         (form.address, "г. Самара, ул. Ленина, 1"), (form.login, "sidorova"),
                         (form.password, "pass1234")):
        entry.insert(0, value)
    form.no_middle_var.set(True)
    form._on_no_middle_name()
    form.birth_date.var.set("01.04.1999")
    form.hire_date.var.set("2025-03-01")  # неверный формат
    form.role.current(list(Role).index(Role.COOK) + 1)

    dialog.save()
    assert "ДД.ММ.ГГГГ" in form.error_text("hire_date")
    form.hire_date.var.set("01.03.2025")
    dialog.save()  # без фото и договора карточка не сохраняется
    assert "фотографию" in form.error_text("photo_file") and form.photo.has_error()
    assert "договора" in form.error_text("contract_file")

    form.photo.handle_drop([files.photo_png])            # фото — перетаскиванием
    choose_in_dialog(monkeypatch, files.contract)        # договор — кнопкой «Добавить»
    form.contract.add_button.invoke()
    dialog.save()
    assert shown[-1] == ("info", "Сотрудник Сидорова Мария добавлен.")
    user = ctx.auth.login("sidorova", "pass1234")
    assert ctx.storage.absolute(user.photo_path).read_bytes() == files.photo_png.read_bytes()
    assert ctx.storage.absolute(user.contract_path).read_bytes() == files.contract.read_bytes()


def test_fire_employee_from_card(root, ctx, admin, staff, make_shift, shown):
    from cafe.ui.admin.employee_card import EmployeeCardDialog

    make_shift(day=NOW.date() + timedelta(days=2))
    dialog = EmployeeCardDialog(root, ctx, admin, staff.waiters[0].id)
    assert dialog.can_fire
    dialog.fire()
    assert shown[0][0] == "ask"
    assert shown[-1][0] == "warn" and "не меньше 4" in shown[-1][1]
    assert not EmployeeCardDialog(root, ctx, admin, admin.id).can_fire  # себя уволить нельзя


# ---------------------------------------------------------------- сценарии ролей

def test_admin_screens(root, ctx, admin, staff, table_ids, insert_order, shown):
    from cafe.ui.admin.main_window import AdminFrame
    from cafe.ui.admin.shift_dialog import ShiftDialog

    frame = AdminFrame(root, ctx, admin, lambda: None)
    assert frame.tab_titles() == ["Сотрудники", "Заказы", "Смены", "Отчёты"]
    assert frame.employees_tab.table.row_count() == 8

    # смена через диалог: неверный состав, затем верный
    dialog = ShiftDialog(root, ctx, admin, None)
    for user in (staff.waiters[0], staff.cooks[0]):
        dialog.staff_vars[user.id].set(True)
    dialog._staff_changed()
    dialog.save()
    assert "не меньше 4" in shown[-1][1]
    for user in (staff.waiters[1], staff.cooks[1]):
        dialog.staff_vars[user.id].set(True)
    dialog._staff_changed()
    dialog.start_combo.set("08:00")
    dialog.end_combo.set("23:30")
    dialog.assign(table_ids[0], staff.waiters[0].id)
    dialog.assign(table_ids[1], staff.waiters[1].id)
    dialog.save()
    assert shown[-1] == ("info", "Смена создана.")
    shift = ctx.shifts.get_active_shift()
    assert {a.table_id: a.waiter_id for a in shift.table_assignments} == {
        table_ids[0]: staff.waiters[0].id, table_ids[1]: staff.waiters[1].id}

    insert_order(shift, staff.waiters[0], table_ids[0], OrderStatus.READY)
    frame.orders_tab.refresh()
    assert frame.orders_tab.table.row_count() == 1
    frame.orders_tab.set_filters(status=OrderStatus.PAID)
    assert frame.orders_tab.table.row_count() == 0
    frame.shifts_tab.refresh()
    assert frame.shifts_tab.table.row_count() == 1
    frame.reports_tab.refresh()
    frame.reports_tab.build_orders_report()
    assert frame.reports_tab.view.report.title == "Отчёт о заказах за смену"
    frame.destroy()


def test_waiter_cook_payment_flow(root, ctx, staff, make_shift, table_ids, shown, monkeypatch, tmp_path):
    from cafe.ui.common.order_card import OrderCardDialog
    from cafe.ui.cook.main_window import REFRESH_INTERVAL_MS, CookFrame
    from cafe.ui.waiter.main_window import WaiterFrame
    from cafe.ui.waiter.new_order_dialog import NewOrderDialog
    from cafe.ui.waiter.payment_dialog import PaymentDialog

    make_shift()
    waiter, cook = staff.waiters[0], staff.cooks[0]
    wf = WaiterFrame(root, ctx, waiter, lambda: None)
    assert "№1, №2" in wf.shift_info.cget("text")
    assert str(wf.new_button.cget("state")) == "normal"

    dialog = NewOrderDialog(root, ctx, waiter, wf.view.active_shift, wf.view.my_tables)
    dialog.save()  # пусто: нет столика и позиций
    assert shown[-1][0] == "warn"
    dialog.editor.select_table(table_ids[0])
    dialog.editor.guests.set(3)
    dialog.editor.menu_combo.current(0)
    dialog.editor.qty.set(2)
    dialog.editor.add_current()
    dialog.editor.add_current()  # та же позиция ещё раз — количество складывается
    dialog.save()
    order_id = dialog.created_order_id
    assert order_id and "создан" in shown[-1][1]
    wf.refresh()
    assert wf.table.row_count() == 1

    card = OrderCardDialog(root, ctx, waiter, order_id)
    assert card.action_buttons() == []  # официант не меняет статусы кухни

    cf = CookFrame(root, ctx, cook, lambda: None)
    assert cf.table.row_count() == 1 and cf._timer is not None and REFRESH_INTERVAL_MS == 10_000
    cook_card = OrderCardDialog(root, ctx, cook, order_id)
    assert [t for t, _ in cook_card.action_buttons()] == ["Начать готовить → «Готовится»"]
    cook_card.change_status(OrderStatus.COOKING)
    cook_card.change_status(OrderStatus.READY)
    assert cook_card.order.status == OrderStatus.READY and cook_card.action_buttons() == []
    cf.refresh()
    assert cf.table.row_values(0)[7] == "Готов"

    card.reload()
    assert [t for t, _ in card.action_buttons()] == ["Принять оплату → «Оплачен»"]
    pay = PaymentDialog(root, ctx, waiter, card.order)
    assert str(pay.pay_button.cget("state")) == "disabled"
    pay.select_method(PaymentMethod.CARD)
    pdf = tmp_path / "pko.pdf"
    monkeypatch.setattr(save_module.filedialog, "asksaveasfilename", lambda **k: str(pdf))
    pay.pay()
    assert pay.paid_order.status == OrderStatus.PAID and pdf.read_bytes().startswith(b"%PDF")
    card.reload()
    assert [t for t, _ in card.action_buttons()] == ["Сохранить ПКО в PDF…"]

    wf.open_report()
    report = wf.report_window.view.report
    assert report.title == "Отчёт официанта" and [r.number for r in report.rows] == [order_id]
    wf.destroy()
    cf.destroy()


def test_controller_login_logout(root, ctx, admin):
    from cafe.ui.admin.main_window import AdminFrame
    from cafe.ui.app import AppController
    from cafe.ui.login_window import LoginFrame

    controller = AppController(root, ctx)
    assert controller.start()
    root.withdraw()
    login = controller.current
    assert isinstance(login, LoginFrame)
    login.login_entry.insert(0, "admin")
    login.password_entry.insert(0, "wrong")
    login.submit()
    assert "Неверный" in login.error_label.cget("text")
    login.password_entry.insert(0, "admin123")
    login.submit()
    assert isinstance(controller.current, AdminFrame)
    controller.current.logout()
    assert isinstance(controller.current, LoginFrame)
    controller.current.destroy()


# ---------------------------------------------------------------- кириллица в PDF

def _pdf_unicode_chars(path: Path) -> set[str]:
    """Символы, которые PDF сопоставляет глифам встроенного шрифта (таблицы ToUnicode)."""
    import re
    import zlib

    data = path.read_bytes()
    chars: set[str] = set()
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            text = zlib.decompress(match.group(1)).decode("latin-1")
        except zlib.error:
            text = match.group(1).decode("latin-1")
        if "begincmap" not in text:
            continue
        for pair in re.findall(r"<([0-9A-F]{4})> <([0-9A-F]+)>", text):
            chars.add(bytes.fromhex(pair[1]).decode("utf-16-be"))
    return chars


def test_cyrillic_font_embedded_in_pdf(ctx, staff, make_shift, table_ids, insert_order, admin, tmp_path):
    from cafe.reports.export import export_receipt, export_report

    order_id = insert_order(make_shift(), staff.waiters[0], table_ids[0], OrderStatus.READY)
    order = ctx.payments.pay_order(staff.waiters[0], order_id, PaymentMethod.CASH)

    report_pdf = export_report(ctx.reports.revenue_report(admin), tmp_path / "revenue.pdf")
    data = report_pdf.read_bytes()
    assert b"/FontFile2" in data and b"/BaseFont /DejaVuSans" in data and b"/ToUnicode" in data
    chars = _pdf_unicode_chars(report_pdf)
    for phrase in ("Отчёт о выручке", "Наличный расчёт", "Итого выручка", "Сформировал", "Оплачен", "₽"):
        assert set(phrase.replace(" ", "")) <= chars, phrase
    receipt_pdf = export_receipt(order, tmp_path / "pko.pdf")
    assert set("ПРИХОДНЫЙКАССОВЫЙОРДЕРСуммапрописью") <= _pdf_unicode_chars(receipt_pdf)


def test_long_report_paginated(ctx, admin, staff, make_shift, table_ids, insert_order):
    import re

    from cafe.reports.pdf_report import build_report_pdf

    shift = make_shift()
    for _ in range(60):
        insert_order(shift, staff.waiters[0], table_ids[0])
    data = build_report_pdf(ctx.reports.orders_report(admin, shift.id)).to_bytes()
    assert int(re.search(rb"/Count (\d+)", data).group(1)) >= 2


# ---------------------------------------------------------------- запуск приложения

@pytest.mark.parametrize("with_admin", [False, True], ids=["first_run", "login"])
def test_application_starts(tmp_path, make_data, with_admin):
    """Настоящий запуск `python -m cafe` в отдельном процессе: окно открывается, процесс не падает."""
    import os
    import subprocess
    import time

    from cafe.bootstrap import build_context
    from cafe.config import PROJECT_ROOT, Settings

    data_dir = tmp_path / "data"
    if with_admin:
        context = build_context(Settings(data_dir=data_dir, db_path=str(data_dir / "cafe.db")))
        context.employees.create_first_admin(make_data(login="admin"))
        context.close()
    env = {**os.environ, "CAFE_DATA_DIR": str(data_dir)}
    env.pop("CAFE_DB_PATH", None)
    proc = subprocess.Popen([sys.executable, "-m", "cafe"], cwd=PROJECT_ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        time.sleep(4)
        alive = proc.poll() is None
    finally:
        proc.kill()
        _, stderr = proc.communicate(timeout=10)
    assert alive, stderr.decode("utf-8", "replace")
    log = (data_dir / "logs" / "cafe.log").read_text(encoding="utf-8")
    assert "Запуск приложения" in log
    assert "ERROR" not in log and "CRITICAL" not in log, log
    if with_admin:
        assert "Приложение готово к работе" in log
