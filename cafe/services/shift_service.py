"""Смены: создание, состав, закрепление столиков, активная смена."""
from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum

from sqlalchemy.orm import Session

from cafe.db import SessionFactory
from cafe.formatting import plural, shift_label
from cafe.models import EmployeeStatus, Role, Shift, ShiftStaff, TableAssignment, User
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
    def __init__(self, session_factory: SessionFactory, clock: Clock) -> None:
        self._sf = session_factory
        self._clock = clock

    # ------------------------------------------------------------------ чтение

    def list_shifts(self, actor: User) -> list[Shift]:
        with self._sf() as session:
            require(session, actor, Action.MANAGE_SHIFTS)
            return ShiftRepository(session).list_all()

    def get_shift(self, actor: User, shift_id: int) -> Shift:
        with self._sf() as session:
            require(session, actor, Action.MANAGE_SHIFTS)
            return self._get(session, shift_id)

    def get_active_shift(self) -> Shift | None:
        """Смена, в интервал которой попадает текущий момент."""
        with self._sf() as session:
            return ShiftRepository(session).find_active(self._clock.now())

    def assignable_staff(self, actor: User) -> list[User]:
        """Работающие официанты и повара — кандидаты в состав смены."""
        with self._sf() as session:
            require(session, actor, Action.MANAGE_SHIFTS)
            return UserRepository(session).list_active_by_roles(list(STAFF_ROLES))

    def state(self, shift: Shift) -> ShiftState:
        return shift_state(shift, self._clock.now())

    # ------------------------------------------------------------------ изменение

    def create_shift(self, actor: User, data: ShiftData) -> Shift:
        with self._sf.begin() as session:
            admin = require(session, actor, Action.MANAGE_SHIFTS)
            self._validate(session, data, existing=None)
            assert data.start_at and data.end_at
            shift = ShiftRepository(session).add(
                Shift(start_at=data.start_at, end_at=data.end_at,
                      created_by_id=admin.id, created_at=self._clock.now())
            )
            self._apply_staff(session, shift, data)
            log.info("%s создал смену %s", admin.login, shift_label(shift))
            shift_id = shift.id
        return self._reload(shift_id)

    def update_shift(self, actor: User, shift_id: int, data: ShiftData) -> Shift:
        with self._sf.begin() as session:
            admin = require(session, actor, Action.MANAGE_SHIFTS)
            shift = self._get(session, shift_id)
            if shift_state(shift, self._clock.now()) == ShiftState.FINISHED:
                raise BusinessRuleError("Завершённую смену изменить нельзя.")
            self._validate(session, data, existing=shift)
            assert data.start_at and data.end_at
            shift.start_at, shift.end_at = data.start_at, data.end_at
            self._apply_staff(session, shift, data)
            log.info("%s изменил смену %s", admin.login, shift_label(shift))
        return self._reload(shift_id)

    def delete_shift(self, actor: User, shift_id: int) -> None:
        with self._sf.begin() as session:
            admin = require(session, actor, Action.MANAGE_SHIFTS)
            shift = self._get(session, shift_id)
            if shift_state(shift, self._clock.now()) != ShiftState.FUTURE:
                raise BusinessRuleError("Удалить можно только смену, которая ещё не началась.")
            if OrderRepository(session).count_for_shift(shift_id):
                raise BusinessRuleError("В смене есть заказы, удалить её нельзя.")
            label = shift_label(shift)
            ShiftRepository(session).delete(shift)
            log.info("%s удалил смену %s", admin.login, label)

    # ------------------------------------------------------------------ внутреннее

    def _get(self, session: Session, shift_id: int) -> Shift:
        shift = ShiftRepository(session).get(shift_id)
        if shift is None:
            raise NotFoundError("Смена не найдена.")
        return shift

    def _reload(self, shift_id: int) -> Shift:
        with self._sf() as session:
            return self._get(session, shift_id)

    def _validate(self, session: Session, data: ShiftData, existing: Shift | None) -> None:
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
                overlapping = ShiftRepository(session).find_overlapping(
                    data.start_at, data.end_at, exclude_id=existing.id if existing else None
                )
                if overlapping:
                    e["overlap"] = f"Смена пересекается со сменой {shift_label(overlapping[0])}."

        # состав
        users_repo = UserRepository(session)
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
            orders = OrderRepository(session)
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
        tables = TableRepository(session)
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

    def _apply_staff(self, session: Session, shift: Shift, data: ShiftData) -> None:
        """Записывает состав и закрепления. Порядок важен из-за ограничений целостности."""
        # 1) убрать старые закрепления
        for assignment in list(shift.table_assignments):
            shift.table_assignments.remove(assignment)
        session.flush()
        # 2) состав
        wanted = list(dict.fromkeys(data.staff_ids))
        for member in list(shift.staff):
            if member.user_id not in wanted:
                shift.staff.remove(member)
        session.flush()
        present = {m.user_id for m in shift.staff}
        for user_id in wanted:
            if user_id not in present:
                shift.staff.append(ShiftStaff(user_id=user_id))
        session.flush()
        # 3) закрепления
        for table_id, waiter_id in data.assignments.items():
            shift.table_assignments.append(TableAssignment(table_id=table_id, waiter_id=waiter_id))
        session.flush()

    def remove_user_from_future_shifts(self, session: Session, user: User) -> tuple[list[Shift], list[str]]:
        """Снимает сотрудника с ещё не начавшихся смен.

        Возвращает (затронутые смены, предупреждения о нарушении правил состава).
        Вызывается из сервиса сотрудников внутри его транзакции.
        """
        shifts = ShiftRepository(session).future_for_user(user.id, self._clock.now())
        warnings: list[str] = []
        for shift in shifts:
            for assignment in [a for a in shift.table_assignments if a.waiter_id == user.id]:
                shift.table_assignments.remove(assignment)
            session.flush()
            for member in [m for m in shift.staff if m.user_id == user.id]:
                shift.staff.remove(member)
            session.flush()
            problems = composition_problems(m.user for m in shift.staff)
            if problems:
                warnings.append(f"Смена {shift_label(shift)}: " + "; ".join(problems) + ".")
        return shifts, warnings
