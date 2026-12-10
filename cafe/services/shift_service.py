"""Смены: создание, состав, закрепление столиков, активная смена."""
from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum

from cafe.db import Database
from cafe.formatting import plural, shift_label
from cafe.models import EmployeeStatus, Role, Shift, User
from cafe.repositories import OrderRepository, ShiftRepository, TableRepository, UserRepository
from cafe.services.clock import Clock
from cafe.services.errors import BusinessRuleError, NotFoundError, ValidationError
from cafe.services.permissions import Action, require

log = logging.getLogger(__name__)

MIN_STAFF = 4
MAX_STAFF = 7
HORIZON_DAYS = 5
MAX_DURATION = timedelta(hours=24)
STAFF_ROLES = (Role.WAITER, Role.COOK)


class ShiftState(StrEnum):
    FUTURE = "future"
    ACTIVE = "active"
    FINISHED = "finished"

    @property
    def label(self) -> str:
        return {"future": "Запланирована", "active": "Активная", "finished": "Завершена"}[self.value]


@dataclass
class ShiftData:
    start_at: datetime | None
    end_at: datetime | None
    staff_ids: list[int] = field(default_factory=list)
    assignments: dict[int, int] = field(default_factory=dict)  # table_id -> waiter_id


def build_shift_times(day: date, start: time, end: time) -> tuple[datetime, datetime]:
    """Если время окончания не позже начала, смена заканчивается на следующий день."""
    start_at = datetime.combine(day, start)
    end_at = datetime.combine(day, end)
    if end_at <= start_at:
        end_at += timedelta(days=1)
    return start_at, end_at


def shift_state(shift: Shift, moment: datetime) -> ShiftState:
    if moment < shift.start_at:
        return ShiftState.FUTURE
    if moment < shift.end_at:
        return ShiftState.ACTIVE
    return ShiftState.FINISHED


def composition_problems(staff: Iterable[User]) -> list[str]:
    """Нарушения правил состава смены (пустой список — состав допустим)."""
    staff = list(staff)
    problems: list[str] = []
    n = len(staff)
    if n < MIN_STAFF:
        problems.append(f"в составе {plural(n, 'сотрудник', 'сотрудника', 'сотрудников')}, нужно не меньше {MIN_STAFF}")
    elif n > MAX_STAFF:
        problems.append(f"в составе {plural(n, 'сотрудник', 'сотрудника', 'сотрудников')}, нужно не больше {MAX_STAFF}")
    if not any(u.role == Role.WAITER for u in staff):
        problems.append("нет ни одного официанта")
    if not any(u.role == Role.COOK for u in staff):
        problems.append("нет ни одного повара")
    return problems


class ShiftService:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    # ------------------------------------------------------------------ чтение

    def list_shifts(self, actor: User) -> list[Shift]:
        with self._db.read() as conn:
            require(conn, actor, Action.MANAGE_SHIFTS)
            return ShiftRepository(conn).list_all()

    def get_shift(self, actor: User, shift_id: int) -> Shift:
        with self._db.read() as conn:
            require(conn, actor, Action.MANAGE_SHIFTS)
            return self._get(conn, shift_id)

    def get_active_shift(self) -> Shift | None:
        """Смена, в интервал которой попадает текущий момент."""
        with self._db.read() as conn:
            return ShiftRepository(conn).find_active(self._clock.now())

    def assignable_staff(self, actor: User) -> list[User]:
        """Работающие официанты и повара — кандидаты в состав смены."""
        with self._db.read() as conn:
            require(conn, actor, Action.MANAGE_SHIFTS)
            return UserRepository(conn).list_active_by_roles(list(STAFF_ROLES))

    def state(self, shift: Shift) -> ShiftState:
        return shift_state(shift, self._clock.now())

    # ------------------------------------------------------------------ изменение

    def create_shift(self, actor: User, data: ShiftData) -> Shift:
        with self._db.transaction() as conn:
            admin = require(conn, actor, Action.MANAGE_SHIFTS)
            self._validate(conn, data, existing=None)
            assert data.start_at and data.end_at
            repo = ShiftRepository(conn)
            shift_id = repo.add(data.start_at, data.end_at, admin.id, self._clock.now())
            repo.replace_staff(shift_id, list(dict.fromkeys(data.staff_ids)), data.assignments)
            shift = self._get(conn, shift_id)
            log.info("%s создал смену %s", admin.login, shift_label(shift))
        return shift

    def update_shift(self, actor: User, shift_id: int, data: ShiftData) -> Shift:
        with self._db.transaction() as conn:
            admin = require(conn, actor, Action.MANAGE_SHIFTS)
            shift = self._get(conn, shift_id)
            if shift_state(shift, self._clock.now()) == ShiftState.FINISHED:
                raise BusinessRuleError("Завершённую смену изменить нельзя.")
            self._validate(conn, data, existing=shift)
            assert data.start_at and data.end_at
            repo = ShiftRepository(conn)
            repo.update_times(shift_id, data.start_at, data.end_at)
            repo.replace_staff(shift_id, list(dict.fromkeys(data.staff_ids)), data.assignments)
            shift = self._get(conn, shift_id)
            log.info("%s изменил смену %s", admin.login, shift_label(shift))
        return shift

    def delete_shift(self, actor: User, shift_id: int) -> None:
        with self._db.transaction() as conn:
            admin = require(conn, actor, Action.MANAGE_SHIFTS)
            shift = self._get(conn, shift_id)
            if shift_state(shift, self._clock.now()) != ShiftState.FUTURE:
                raise BusinessRuleError("Удалить можно только смену, которая ещё не началась.")
            if OrderRepository(conn).count_for_shift(shift_id):
                raise BusinessRuleError("В смене есть заказы, удалить её нельзя.")
            label = shift_label(shift)
            ShiftRepository(conn).delete(shift_id)
            log.info("%s удалил смену %s", admin.login, label)

    # ------------------------------------------------------------------ внутреннее

    def _get(self, conn: sqlite3.Connection, shift_id: int) -> Shift:
        shift = ShiftRepository(conn).get(shift_id)
        if shift is None:
            raise NotFoundError("Смена не найдена.")
        return shift

    def _validate(self, conn: sqlite3.Connection, data: ShiftData, existing: Shift | None) -> None:
        e: dict[str, str] = {}
        today = self._clock.today()

        if data.start_at is None or data.end_at is None:
            e["time"] = "Укажите дату, время начала и окончания смены."
        else:
            if data.end_at <= data.start_at:
                e["time"] = "Время окончания должно быть позже начала."
            elif data.end_at - data.start_at > MAX_DURATION:
                e["time"] = "Смена не может длиться больше 24 часов."
            start_changed = existing is None or existing.start_at != data.start_at
            if start_changed and not today <= data.start_at.date() <= today + timedelta(days=HORIZON_DAYS):
                e["date"] = (
                    f"Смену можно создать на дату с {today:%d.%m.%Y} "
                    f"по {today + timedelta(days=HORIZON_DAYS):%d.%m.%Y}."
                )
            if "time" not in e:
                overlapping = ShiftRepository(conn).find_overlapping(
                    data.start_at, data.end_at, exclude_id=existing.id if existing else None
                )
                if overlapping:
                    e["overlap"] = f"Смена пересекается со сменой {shift_label(overlapping[0])}."

        # состав
        users_repo = UserRepository(conn)
        current_ids = {s.user_id for s in existing.staff} if existing else set()
        staff: list[User] = []
        for user_id in dict.fromkeys(data.staff_ids):  # без повторов, порядок сохраняется
            user = users_repo.get(user_id)
            if user is None:
                e[f"staff_{user_id}"] = "Сотрудник не найден."
            elif user.role not in STAFF_ROLES:
                e[f"staff_{user_id}"] = f"{user.short_name}: на смену назначаются только официанты и повара."
            elif user.status != EmployeeStatus.ACTIVE and user_id not in current_ids:
                e[f"staff_{user_id}"] = f"{user.short_name}: сотрудник уволен."
            else:
                staff.append(user)
        problems = composition_problems(staff)
        if problems and not any(k.startswith("staff_") for k in e):
            e["staff"] = "Состав смены: " + "; ".join(problems) + "."

        if existing is not None:
            orders = OrderRepository(conn)
            removed = current_ids - {u.id for u in staff}
            for user_id in removed:
                if orders.count_for_staff(existing.id, user_id):
                    user = users_repo.get(user_id)
                    e[f"remove_{user_id}"] = (
                        f"{user.short_name if user else user_id}: у сотрудника есть заказы в этой смене, "
                        "убрать его из состава нельзя."
                    )

        # закрепление столиков
        waiter_ids = {u.id for u in staff if u.role == Role.WAITER}
        tables = TableRepository(conn)
        for table_id, waiter_id in data.assignments.items():
            table = tables.get(table_id)
            if table is None:
                e[f"table_{table_id}"] = "Столик не найден."
            elif waiter_id not in waiter_ids:
                e[f"table_{table_id}"] = (
                    f"Столик № {table.number} можно закрепить только за официантом из состава смены."
                )

        if e:
            raise ValidationError.from_fields(e)

    def remove_user_from_future_shifts(self, conn: sqlite3.Connection, user: User) -> tuple[list[Shift], list[str]]:
        """Снимает сотрудника с ещё не начавшихся смен.

        Возвращает (затронутые смены, предупреждения о нарушении правил состава).
        Вызывается из сервиса сотрудников внутри его транзакции.
        """
        repo = ShiftRepository(conn)
        shifts = repo.future_for_user(user.id, self._clock.now())
        warnings: list[str] = []
        updated: list[Shift] = []
        for shift in shifts:
            repo.remove_user(shift.id, user.id)
            fresh = repo.get(shift.id)
            assert fresh is not None
            updated.append(fresh)
            problems = composition_problems(m.user for m in fresh.staff)
            if problems:
                warnings.append(f"Смена {shift_label(fresh)}: " + "; ".join(problems) + ".")
        return updated, warnings
