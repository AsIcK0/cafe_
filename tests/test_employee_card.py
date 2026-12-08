"""Обязательность полей карточки сотрудника и правила для файлов."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import func, select

from cafe.models import Role, User
from cafe.services.errors import PermissionDenied, ValidationError
from cafe.services.file_storage import MAX_FILE_SIZE, FileKind, file_dialog_filter


def _errors(ctx, admin, data) -> dict[str, str]:
    with pytest.raises(ValidationError) as info:
        ctx.employees.create_employee(admin, data)
    return info.value.field_errors


def test_valid_card_saved_with_files_copied(ctx, admin, make_data):
    user = ctx.employees.create_employee(admin, make_data(login="cook1", role=Role.COOK))
    assert user.photo_path.startswith("files/photos/")
    assert user.contract_path.startswith("files/contracts/")
    assert ctx.storage.absolute(user.photo_path).is_file()
    assert ctx.storage.absolute(user.contract_path).is_file()


@pytest.mark.parametrize(
    "field",
    ["last_name", "first_name", "middle_name", "phone", "address", "login", "password"],
)
def test_required_text_fields(ctx, admin, make_data, field):
    assert field in _errors(ctx, admin, make_data(**{field: "   "}))


@pytest.mark.parametrize("field", ["birth_date", "hire_date", "role", "status"])
def test_required_choice_fields(ctx, admin, make_data, field):
    assert field in _errors(ctx, admin, make_data(**{field: None}))


def test_middle_name_optional_with_flag(ctx, admin, make_data):
    user = ctx.employees.create_employee(admin, make_data(middle_name="", no_middle_name=True))
    assert user.middle_name is None
    assert user.no_middle_name is True


def test_card_not_saved_without_photo(ctx, admin, make_data):
    assert "photo_file" in _errors(ctx, admin, make_data(photo_file=None))


def test_card_not_saved_without_contract(ctx, admin, make_data):
    assert "contract_file" in _errors(ctx, admin, make_data(contract_file=None))


def test_photo_png_accepted(ctx, admin, make_data, files):
    user = ctx.employees.create_employee(admin, make_data(photo_file=files.photo_png))
    assert user.photo_path.endswith(".png")


def test_photo_pdf_rejected(ctx, admin, make_data, files):
    assert "photo_file" in _errors(ctx, admin, make_data(photo_file=files.contract))


def test_contract_image_accepted(ctx, admin, make_data, files):
    user = ctx.employees.create_employee(admin, make_data(contract_file=files.photo))
    assert user.contract_path.endswith(".jpg")


def test_file_over_10_mb_rejected(ctx, admin, make_data, files):
    big = files.dir / "big.jpg"
    big.write_bytes(b"\xff\xd8\xff" + b"\x00" * MAX_FILE_SIZE)
    assert "photo_file" in _errors(ctx, admin, make_data(photo_file=big))


def test_uppercase_extension_accepted(ctx, admin, make_data, files):
    upper = files.dir / "IMG_0001.JPG"
    upper.write_bytes(files.photo.read_bytes())
    user = ctx.employees.create_employee(admin, make_data(photo_file=upper))
    assert user.photo_path.endswith(".jpg")


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (FileKind.PHOTO, "*.jpg *.JPG *.jpeg *.JPEG *.png *.PNG"),
        (FileKind.CONTRACT, "*.pdf *.PDF *.jpg *.JPG *.jpeg *.JPEG *.png *.PNG"),
    ],
)
def test_file_dialog_filter_lists_both_cases(kind, expected):
    """На Linux диалог Qt учитывает регистр: файлы с камеры (IMG_0001.JPG) должны быть видны."""
    assert file_dialog_filter(kind).endswith(f"({expected})")


def test_fake_extension_rejected(ctx, admin, make_data, files):
    fake = files.dir / "fake.png"
    fake.write_bytes(b"not an image at all")
    assert "photo_file" in _errors(ctx, admin, make_data(photo_file=fake))


def test_duplicate_login_rejected(ctx, admin, make_data):
    ctx.employees.create_employee(admin, make_data(login="same"))
    assert "login" in _errors(ctx, admin, make_data(login="SAME"))


def test_bad_phone_rejected(ctx, admin, make_data):
    assert "phone" in _errors(ctx, admin, make_data(phone="12-34"))


def test_birth_date_in_future_rejected(ctx, admin, make_data):
    assert "birth_date" in _errors(ctx, admin, make_data(birth_date=date(2030, 1, 1)))


def test_too_young_at_hire_rejected(ctx, admin, make_data):
    assert "hire_date" in _errors(
        ctx, admin, make_data(birth_date=date(2015, 1, 1), hire_date=date(2026, 1, 1))
    )


def test_short_password_rejected(ctx, admin, make_data):
    assert "password" in _errors(ctx, admin, make_data(password="123"))


def test_failed_save_leaves_no_files_and_no_rows(ctx, admin, make_data):
    files_before = set(ctx.storage.base_dir.rglob("*.*"))
    _errors(ctx, admin, make_data(contract_file=None))
    assert set(ctx.storage.base_dir.rglob("*.*")) == files_before
    with ctx.session_factory() as s:
        assert s.scalar(select(func.count()).select_from(User)) == 1


@pytest.mark.parametrize("role", [Role.WAITER, Role.COOK])
def test_only_admin_creates_employees(ctx, admin, make_data, role):
    other = ctx.employees.create_employee(admin, make_data(login=f"{role}1", role=role))
    with pytest.raises(PermissionDenied):
        ctx.employees.create_employee(other, make_data(login="intruder"))
