"""Интерфейс (offscreen): drag-and-drop и кнопка «Добавить» для фото и договора; кириллица в PDF."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import date  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDropEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cafe.models import Role  # noqa: E402
from cafe.services.file_storage import FileKind  # noqa: E402
from cafe.ui.common import file_drop_field as fdf_module  # noqa: E402
from cafe.ui.common.file_drop_field import FileDropField  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def errors(monkeypatch):
    shown: list[str] = []
    monkeypatch.setattr(fdf_module, "show_error", lambda parent, text, *a, **k: shown.append(text))
    return shown


def _mime(path: Path) -> QMimeData:
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    return mime


def drag_and_drop(field: FileDropField, path: Path) -> bool:
    """Имитирует перетаскивание файла из проводника. Возвращает, принял ли виджет перетаскивание."""
    mime = _mime(path)
    enter = QDragEnterEvent(QPointF(10, 10), Qt.DropAction.CopyAction, mime,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(field, enter)
    if not enter.isAccepted():
        return False
    drop = QDropEvent(QPointF(10, 10), Qt.DropAction.CopyAction, mime,
                      Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(field, drop)
    return True


def click_add(field: FileDropField, path: Path, monkeypatch) -> None:
    """Нажимает «Добавить» и «выбирает» файл в диалоге проводника."""
    monkeypatch.setattr(fdf_module.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(path), "")))
    field.add_button.click()


# ---------------------------------------------------------------- фото

def test_photo_drag_and_drop(qapp, files, errors):
    field = FileDropField(FileKind.PHOTO)
    assert field.acceptDrops()
    assert drag_and_drop(field, files.photo_png)
    assert field.new_file() == files.photo_png
    assert errors == []


def test_photo_drop_uppercase_extension(qapp, files, errors):
    upper = files.dir / "IMG_0001.JPG"
    upper.write_bytes(files.photo.read_bytes())
    field = FileDropField(FileKind.PHOTO)
    assert drag_and_drop(field, upper)
    assert field.new_file() == upper


def test_photo_drop_rejects_pdf(qapp, files, errors):
    field = FileDropField(FileKind.PHOTO)
    assert drag_and_drop(field, files.contract) is False
    assert field.new_file() is None


def test_photo_add_button(qapp, files, errors, monkeypatch):
    field = FileDropField(FileKind.PHOTO)
    assert field.add_button.text() == "Добавить"
    click_add(field, files.photo, monkeypatch)
    assert field.new_file() == files.photo


def test_photo_add_button_rejects_broken_file(qapp, files, errors, monkeypatch):
    fake = files.dir / "fake.jpg"
    fake.write_bytes(b"not a jpeg")
    field = FileDropField(FileKind.PHOTO)
    click_add(field, fake, monkeypatch)
    assert field.new_file() is None
    assert errors and "не соответствует формату" in errors[0]


# ---------------------------------------------------------------- договор

@pytest.mark.parametrize("name", ["contract", "photo", "photo_png"])
def test_contract_drag_and_drop(qapp, files, errors, name):
    field = FileDropField(FileKind.CONTRACT)
    path = getattr(files, name)
    assert drag_and_drop(field, path)
    assert field.new_file() == path


def test_contract_add_button(qapp, files, errors, monkeypatch):
    field = FileDropField(FileKind.CONTRACT)
    click_add(field, files.contract, monkeypatch)
    assert field.new_file() == files.contract


def test_contract_drop_rejects_other_formats(qapp, files, errors):
    doc = files.dir / "contract.docx"
    doc.write_bytes(b"PK\x03\x04")
    field = FileDropField(FileKind.CONTRACT)
    assert drag_and_drop(field, doc) is False


# ---------------------------------------------------------------- карточка целиком

def test_employee_card_saved_with_dropped_and_added_files(qapp, ctx, admin, files, errors, monkeypatch):
    from cafe.ui.admin import employee_card as card_module

    infos: list[str] = []
    monkeypatch.setattr(card_module, "show_info", lambda parent, text, *a, **k: infos.append(text))
    monkeypatch.setattr(card_module, "show_error", lambda parent, exc, *a, **k: errors.append(str(exc)))

    dialog = card_module.EmployeeCardDialog(ctx, admin, None)
    form = dialog.form
    form.last_name.setText("Сидорова")
    form.first_name.setText("Мария")
    form.no_middle_name.setChecked(True)
    form.birth_date.set_value(date(1999, 4, 1))
    form.phone.setText("+7 901 234-56-78")
    form.address.setText("г. Самара, ул. Ленина, 1")
    form.role.setCurrentIndex(form.role.findData(Role.COOK.value))
    form.hire_date.set_value(date(2025, 3, 1))
    form.login.setText("sidorova")
    form.password.setText("pass1234")

    dialog._save()  # без фото и договора карточка не сохраняется
    assert infos == []
    assert form.photo.property("error") is True and form.contract.property("error") is True

    assert drag_and_drop(form.photo, files.photo_png)       # фото — перетаскиванием
    click_add(form.contract, files.contract, monkeypatch)    # договор — кнопкой «Добавить»
    dialog._save()
    assert infos == ["Сотрудник Сидорова Мария добавлен."], errors

    user = ctx.auth.login("sidorova", "pass1234")
    assert ctx.storage.absolute(user.photo_path).read_bytes() == files.photo_png.read_bytes()
    assert ctx.storage.absolute(user.contract_path).read_bytes() == files.contract.read_bytes()


# ---------------------------------------------------------------- кириллица в PDF

def test_cyrillic_text_extractable_from_pdf(qapp, ctx, staff, make_shift, table_ids, insert_order, admin, tmp_path):
    """Qt PDF извлекает из отчёта русский текст — значит, шрифт с кириллицей встроен правильно."""
    from PySide6.QtPdf import QPdfDocument

    from cafe.models import OrderStatus, PaymentMethod
    from cafe.reports.export import export_receipt, export_report

    shift = make_shift()
    order_id = insert_order(shift, staff.waiters[0], table_ids[0], OrderStatus.READY)
    order = ctx.payments.pay_order(staff.waiters[0], order_id, PaymentMethod.CASH)

    def text_of(path: Path) -> str:
        doc = QPdfDocument()
        doc.load(str(path))
        assert doc.pageCount() >= 1
        return doc.getAllText(0).text()

    report_text = text_of(export_report(ctx.reports.revenue_report(admin), tmp_path / "revenue.pdf"))
    for phrase in ("Отчёт о выручке", "Наличный расчёт", "Итого выручка", "Сформировал", "Оплачен"):
        assert phrase in report_text

    receipt_text = text_of(export_receipt(order, tmp_path / "pko.pdf"))
    assert "ПРИХОДНЫЙ КАССОВЫЙ ОРДЕР" in receipt_text
    assert "Сумма прописью" in receipt_text


# ---------------------------------------------------------------- запуск приложения

def test_create_application_configures_russian_locale(qapp):
    from PySide6.QtCore import QLocale

    from cafe.ui.app import create_application

    app = create_application([])
    assert app is QApplication.instance()
    assert QLocale().language() == QLocale.Language.Russian


@pytest.mark.parametrize("with_admin", [False, True], ids=["first_run", "login"])
def test_application_starts(tmp_path, make_data, with_admin):
    """Настоящий запуск `python -m cafe` в отдельном процессе: окно открывается, процесс не падает."""
    import subprocess
    import sys
    import time

    from cafe.bootstrap import build_context
    from cafe.config import PROJECT_ROOT, Settings

    data_dir = tmp_path / "data"
    if with_admin:
        db = data_dir / "cafe.db"
        context = build_context(Settings(data_dir=data_dir, database_url=f"sqlite:///{db.as_posix()}"))
        context.employees.create_first_admin(make_data(login="admin"))
        context.close()

    env = {**os.environ, "CAFE_DATA_DIR": str(data_dir), "QT_QPA_PLATFORM": "offscreen"}
    env.pop("CAFE_DB_URL", None)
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
