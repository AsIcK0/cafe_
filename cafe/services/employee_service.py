"""Сотрудники: личные карточки, создание, проверка полей."""
from __future__ import annotations

import dataclasses
import logging
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from cafe.db import SessionFactory
from cafe.models import EmployeeStatus, Role, Shift, User
from cafe.repositories import ShiftRepository, UserRepository
from cafe.services.auth_service import MAX_PASSWORD_BYTES, hash_password
from cafe.services.clock import Clock
from cafe.services.errors import BusinessRuleError, NotFoundError, PermissionDenied, ValidationError
from cafe.services.file_storage import FileKind, FileStorage, check_file
from cafe.services.permissions import Action, require
from cafe.services.shift_service import ShiftService

log = logging.getLogger(__name__)

MIN_AGE_AT_HIRE = 14
MIN_PASSWORD_LENGTH = 6
_LOGIN_RE = re.compile(r"^[A-Za-z0-9_.\-]{3,50}$")
_PHONE_CHARS_RE = re.compile(r"^[+\d\s()\-]+$")


@dataclass
class EmployeeData:
    """Данные формы карточки сотрудника.

    photo_file / contract_file — новый файл, выбранный пользователем (None — оставить прежний).
    password — пустая строка при редактировании означает «не менять».
    """

    last_name: str = ""
    first_name: str = ""
    middle_name: str = ""
    no_middle_name: bool = False
    birth_date: date | None = None
    phone: str = ""
    address: str = ""
    role: Role | None = None
    hire_date: date | None = None
    login: str = ""
    password: str = ""
    status: EmployeeStatus | None = EmployeeStatus.ACTIVE
    photo_file: Path | None = None
    contract_file: Path | None = None


def _add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 февраля
        return d.replace(year=d.year + years, day=28)


@dataclass
class FireResult:
    user: User
    removed_from_shifts: list[Shift]
    warnings: list[str]


class EmployeeService:
    def __init__(
        self,
        session_factory: SessionFactory,
        storage: FileStorage,
        clock: Clock,
        shifts: ShiftService,
    ) -> None:
        self._sf = session_factory
        self._storage = storage
        self._clock = clock
        self._shifts = shifts

    # ------------------------------------------------------------------ чтение

    def list_employees(self, actor: User) -> list[User]:
        with self._sf() as session:
            require(session, actor, Action.MANAGE_EMPLOYEES)
            return UserRepository(session).list_all()

    def get_employee(self, actor: User, user_id: int) -> User:
        with self._sf() as session:
            require(session, actor, Action.MANAGE_EMPLOYEES)
            return self._get(session, user_id)

    def _get(self, session: Session, user_id: int) -> User:
        user = UserRepository(session).get(user_id)
        if user is None:
            raise NotFoundError("Сотрудник не найден.")
        return user

    # ------------------------------------------------------------------ изменение

    def update_employee(self, actor: User, user_id: int, data: EmployeeData) -> User:
        """Сохраняет изменения карточки. Статус здесь не меняется — для этого есть увольнение."""
        old_files: list[str] = []

        def work(session: Session) -> User:
            admin = require(session, actor, Action.MANAGE_EMPLOYEES)
            user = self._get(session, user_id)
            errors = self.validate(session, data, existing=user)
            if data.role is not None and data.role != user.role:
                if user.id == admin.id:
                    errors["role"] = "Нельзя изменить собственную роль."
                elif user.role == Role.ADMIN and UserRepository(session).count_active_admins() <= 1:
                    errors["role"] = "Нельзя изменить роль последнего администратора."
                elif ShiftRepository(session).unfinished_for_user(user.id, self._clock.now()):
                    errors["role"] = (
                        "Сотрудник назначен на текущую или будущие смены. "
                        "Сначала уберите его из состава этих смен."
                    )
            if errors:
                raise ValidationError.from_fields(errors)
            assert data.role is not None
            user.last_name = data.last_name.strip()
            user.first_name = data.first_name.strip()
            user.no_middle_name = data.no_middle_name
            user.middle_name = None if data.no_middle_name else data.middle_name.strip()
            user.birth_date = data.birth_date
            user.phone = data.phone.strip()
            user.address = data.address.strip()
            user.role = data.role
            user.hire_date = data.hire_date
            user.login = data.login.strip()
            if data.password:
                user.password_hash = hash_password(data.password)
            if data.photo_file is not None:
                old_files.append(user.photo_path)
                user.photo_path = self._store(data.photo_file, FileKind.PHOTO)
            if data.contract_file is not None:
                old_files.append(user.contract_path)
                user.contract_path = self._store(data.contract_file, FileKind.CONTRACT)
            session.flush()
            log.info("%s изменил карточку сотрудника %s", admin.login, user.login)
            return user

        user = self._run_with_files(work)
        for relative in old_files:  # старые файлы удаляются только после успешной записи
            self._storage.delete(relative)
        return user

    def fire_employee(self, actor: User, user_id: int) -> FireResult:
        with self._sf.begin() as session:
            admin = require(session, actor, Action.MANAGE_EMPLOYEES)
            user = self._get(session, user_id)
            if user.id == admin.id:
                raise BusinessRuleError("Нельзя уволить самого себя.")
            if user.status == EmployeeStatus.FIRED:
                raise BusinessRuleError("Сотрудник уже уволен.")
            if user.role == Role.ADMIN and UserRepository(session).count_active_admins() <= 1:
                raise BusinessRuleError("Нельзя уволить последнего администратора.")
            user.status = EmployeeStatus.FIRED
            shifts, warnings = self._shifts.remove_user_from_future_shifts(session, user)
            session.flush()
            log.info("%s уволил сотрудника %s; снят со смен: %d", admin.login, user.login, len(shifts))
            return FireResult(user=user, removed_from_shifts=shifts, warnings=warnings)

    # ------------------------------------------------------------------ создание

    def create_first_admin(self, data: EmployeeData) -> User:
        """Создание первого администратора при пустой БД. Роль и статус задаются принудительно."""
        data = dataclasses.replace(data, role=Role.ADMIN, status=EmployeeStatus.ACTIVE)
        return self._run_with_files(lambda s: self._create_first_admin(s, data))

    def _create_first_admin(self, session: Session, data: EmployeeData) -> User:
        if UserRepository(session).count() > 0:
            raise PermissionDenied("Администратор уже создан. Войдите в систему.")
        user = self._create(session, data)
        log.info("Создан первый администратор: %s", user.login)
        return user

    def create_employee(self, actor: User, data: EmployeeData) -> User:
        def work(session: Session) -> User:
            admin = require(session, actor, Action.MANAGE_EMPLOYEES)
            user = self._create(session, data)
            log.info("%s создал сотрудника %s (%s)", admin.login, user.login, user.role)
            return user

        return self._run_with_files(work)

    def _create(self, session: Session, data: EmployeeData) -> User:
        errors = self.validate(session, data, existing=None)
        if data.status == EmployeeStatus.FIRED:
            errors["status"] = "Новый сотрудник создаётся со статусом «Работает»."
        if errors:
            raise ValidationError.from_fields(errors)
        assert data.photo_file and data.contract_file and data.role and data.status
        user = User(
            last_name=data.last_name.strip(),
            first_name=data.first_name.strip(),
            middle_name=None if data.no_middle_name else data.middle_name.strip(),
            no_middle_name=data.no_middle_name,
            birth_date=data.birth_date,
            phone=data.phone.strip(),
            address=data.address.strip(),
            role=data.role,
            hire_date=data.hire_date,
            login=data.login.strip(),
            password_hash=hash_password(data.password),
            status=data.status,
            photo_path=self._store(data.photo_file, FileKind.PHOTO),
            contract_path=self._store(data.contract_file, FileKind.CONTRACT),
            created_at=self._clock.now(),
        )
        return UserRepository(session).add(user)

    # ------------------------------------------------------------------ файлы

    def _store(self, source: Path, kind: FileKind) -> str:
        relative = self._storage.store(source, kind)
        self._stored_in_tx.append(relative)
        return relative

    def _run_with_files(self, work):
        """Выполняет work(session) в транзакции; при ошибке удаляет скопированные файлы."""
        self._stored_in_tx: list[str] = []
        try:
            with self._sf.begin() as session:
                return work(session)
        except Exception:
            for relative in self._stored_in_tx:
                self._storage.delete(relative)
            raise
        finally:
            self._stored_in_tx = []

    # ------------------------------------------------------------------ проверка

    def validate(self, session: Session, data: EmployeeData, existing: User | None) -> dict[str, str]:
        """Проверяет поля карточки. Возвращает {поле: сообщение}; пустой словарь — ошибок нет."""
        e: dict[str, str] = {}
        today = self._clock.today()

        def text_field(name: str, value: str, label: str, empty_msg: str, max_len: int) -> None:
            value = value.strip()
            if not value:
                e[name] = empty_msg
            elif len(value) > max_len:
                e[name] = f"{label}: не больше {max_len} символов."

        text_field("last_name", data.last_name, "Фамилия", "Укажите фамилию.", 100)
        text_field("first_name", data.first_name, "Имя", "Укажите имя.", 100)
        if not data.no_middle_name:
            text_field("middle_name", data.middle_name, "Отчество",
                       "Укажите отчество или отметьте «нет отчества».", 100)

        if data.birth_date is None:
            e["birth_date"] = "Укажите дату рождения."
        elif data.birth_date >= today:
            e["birth_date"] = "Дата рождения должна быть в прошлом."

        if data.hire_date is None:
            e["hire_date"] = "Укажите дату приёма."
        elif data.birth_date and data.hire_date < _add_years(data.birth_date, MIN_AGE_AT_HIRE):
            e["hire_date"] = f"На дату приёма сотруднику должно быть не меньше {MIN_AGE_AT_HIRE} лет."

        phone = data.phone.strip()
        digits = re.sub(r"\D", "", phone)
        if not phone:
            e["phone"] = "Укажите телефон."
        elif not _PHONE_CHARS_RE.match(phone) or not 10 <= len(digits) <= 15 or len(phone) > 20:
            e["phone"] = "Телефон: 10–15 цифр; допускаются +, пробелы, скобки и дефисы."

        text_field("address", data.address, "Адрес", "Укажите адрес.", 255)

        if data.role is None:
            e["role"] = "Выберите роль."

        login = data.login.strip()
        if not login:
            e["login"] = "Укажите логин."
        elif not _LOGIN_RE.match(login):
            e["login"] = "Логин: 3–50 символов — латинские буквы, цифры, точка, дефис, подчёркивание."
        elif UserRepository(session).login_exists(login, exclude_id=existing.id if existing else None):
            e["login"] = "Такой логин уже занят."

        if existing is None or data.password:
            if not data.password:
                e["password"] = "Укажите пароль."
            elif len(data.password) < MIN_PASSWORD_LENGTH:
                e["password"] = f"Пароль: не меньше {MIN_PASSWORD_LENGTH} символов."
            elif len(data.password.encode("utf-8")) > MAX_PASSWORD_BYTES:
                e["password"] = "Пароль слишком длинный."

        if data.status is None:
            e["status"] = "Выберите статус."

        for field, kind, current, missing_msg in (
            ("photo_file", FileKind.PHOTO, existing.photo_path if existing else None,
             "Добавьте фотографию сотрудника."),
            ("contract_file", FileKind.CONTRACT, existing.contract_path if existing else None,
             "Добавьте скан трудового договора."),
        ):
            new_file: Path | None = getattr(data, field)
            if new_file is not None:
                error = check_file(new_file, kind)
                if error:
                    e[field] = error
            elif not current:
                e[field] = missing_msg
        return e
