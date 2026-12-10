"""Создание и изменение смены: время, состав, закрепление столиков."""
from __future__ import annotations

import tkinter as tk
from datetime import date, datetime, time, timedelta
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.formatting import shift_label, table_label
from cafe.models import EmployeeStatus, Role, Shift, User
from cafe.services.errors import ValidationError
from cafe.services.shift_service import HORIZON_DAYS, MAX_STAFF, MIN_STAFF, ShiftData, ShiftState, build_shift_times
from cafe.ui.common import messages
from cafe.ui.common.widgets import Dialog

_NOT_ASSIGNED = "— не закреплён —"
_TIMES = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]


def parse_time(text: str) -> time:
    return datetime.strptime(text.strip(), "%H:%M").time()


class ShiftDialog(Dialog):
    def __init__(self, parent: tk.Misc, ctx: AppContext, actor: User, shift_id: int | None) -> None:
        super().__init__(parent, "Новая смена", size=(1000, 660))
        self._ctx = ctx
        self._actor = actor
        self._shift: Shift | None = ctx.shifts.get_shift(actor, shift_id) if shift_id else None
        state = ctx.shifts.state(self._shift) if self._shift else ShiftState.FUTURE
        self.read_only = state == ShiftState.FINISHED
        today = ctx.clock.today()

        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        title = (f"Смена {shift_label(self._shift)} — {state.label.lower()}" if self._shift else "Новая смена")
        self.title(title)
        ttk.Label(body, text=title, style="Title.TLabel").pack(anchor="w")
        if self.read_only:
            ttk.Label(body, text="Смена завершена и доступна только для просмотра.", style="Hint.TLabel").pack(anchor="w")
        columns = ttk.Frame(body)
        columns.pack(fill="both", expand=True, pady=(8, 0))
        left = ttk.Frame(columns)
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))

        # ---------------- время
        time_box = ttk.LabelFrame(left, text="Время смены", padding=8)
        time_box.pack(fill="x")
        self._dates: list[date] = [today + timedelta(days=i) for i in range(HORIZON_DAYS + 1)]
        if self._shift is not None and self._shift.start_at.date() not in self._dates:
            self._dates.insert(0, self._shift.start_at.date())
        self.date_combo = ttk.Combobox(time_box, state="readonly", width=14,
                                       values=[d.strftime("%d.%m.%Y") for d in self._dates])
        self.start_combo = ttk.Combobox(time_box, values=_TIMES, width=8)
        self.end_combo = ttk.Combobox(time_box, values=_TIMES, width=8)
        if self._shift is None:
            self.date_combo.current(0)
            self.start_combo.set("09:00")
            self.end_combo.set("21:00")
        else:
            self.date_combo.current(self._dates.index(self._shift.start_at.date()))
            self.start_combo.set(f"{self._shift.start_at:%H:%M}")
            self.end_combo.set(f"{self._shift.end_at:%H:%M}")
        for row, (caption, widget) in enumerate((("Дата начала", self.date_combo), ("Начало", self.start_combo),
                                                 ("Окончание", self.end_combo))):
            ttk.Label(time_box, text=caption).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            widget.grid(row=row, column=1, sticky="w", pady=2)
        self.time_hint = ttk.Label(time_box, style="Hint.TLabel")
        self.time_hint.grid(row=3, column=0, columnspan=2, sticky="w")
        for combo in (self.date_combo, self.start_combo, self.end_combo):
            combo.bind("<<ComboboxSelected>>", lambda _e: self._update_time_hint())
            combo.bind("<KeyRelease>", lambda _e: self._update_time_hint())

        # ---------------- состав
        staff_box = ttk.LabelFrame(
            left, text=f"Состав смены (от {MIN_STAFF} до {MAX_STAFF}: минимум 1 официант и 1 повар)", padding=8)
        staff_box.pack(fill="both", expand=True, pady=(8, 0))
        candidates = {u.id: u for u in ctx.shifts.assignable_staff(actor)}
        current_ids: set[int] = set()
        if self._shift is not None:
            for member in self._shift.staff:
                candidates.setdefault(member.user_id, member.user)  # уволенные из текущего состава
                current_ids.add(member.user_id)
        self._staff = sorted(candidates.values(), key=lambda u: (u.last_name, u.first_name))
        self.staff_vars: dict[int, tk.BooleanVar] = {}
        lists = ttk.Frame(staff_box)
        lists.pack(fill="both", expand=True)
        for column, (role, caption) in enumerate(((Role.WAITER, "Официанты"), (Role.COOK, "Повара"))):
            frame = ttk.Frame(lists)
            frame.grid(row=0, column=column, sticky="nw", padx=(0, 30))
            ttk.Label(frame, text=caption, style="Bold.TLabel").pack(anchor="w")
            for user in (u for u in self._staff if u.role == role):
                var = tk.BooleanVar(value=user.id in current_ids)
                text = user.short_name + (" — уволен" if user.status == EmployeeStatus.FIRED else "")
                ttk.Checkbutton(frame, text=text, variable=var, command=self._staff_changed).pack(anchor="w")
                self.staff_vars[user.id] = var
        self.staff_counter = ttk.Label(staff_box)
        self.staff_counter.pack(anchor="w", pady=(6, 0))

        # ---------------- столики
        tables_box = ttk.LabelFrame(columns, text="Закрепление столиков за официантами", padding=8)
        tables_box.pack(side="left", fill="both", expand=True)
        self._tables = ctx.orders.list_tables(actor)
        self._initial = {a.table_id: a.waiter_id for a in self._shift.table_assignments} if self._shift else {}
        self.assign_combos: dict[int, ttk.Combobox] = {}
        self._combo_waiters: dict[int, list[int | None]] = {}
        for row, table in enumerate(self._tables):
            ttk.Label(tables_box, text=table_label(table).removeprefix("Столик ")).grid(
                row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            combo = ttk.Combobox(tables_box, state="readonly", width=26)
            combo.grid(row=row, column=1, sticky="w", pady=2)
            self.assign_combos[table.id] = combo

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Закрыть" if self.read_only else "Отмена", command=self.reject).pack(side="right")
        if not self.read_only:
            ttk.Button(buttons, text="Сохранить", command=self.save).pack(side="right", padx=6)

        self._rebuild_combos(initial=True)
        self._update_counter()
        self._update_time_hint()
        if self.read_only:
            for widget in (self.date_combo, self.start_combo, self.end_combo, *self.assign_combos.values()):
                widget.configure(state="disabled")

    # ---------------------------------------------------------------- данные

    def selected_ids(self, role: Role | None = None) -> list[int]:
        return [u.id for u in self._staff if self.staff_vars[u.id].get() and (role is None or u.role == role)]

    def times(self) -> tuple[datetime, datetime]:
        day = self._dates[self.date_combo.current()]
        return build_shift_times(day, parse_time(self.start_combo.get()), parse_time(self.end_combo.get()))

    def data(self) -> ShiftData:
        start_at, end_at = self.times()
        assignments = {}
        for table_id, combo in self.assign_combos.items():
            waiter_id = self._combo_waiters[table_id][combo.current()] if combo.current() >= 0 else None
            if waiter_id is not None:
                assignments[table_id] = waiter_id
        waiters = self.selected_ids(Role.WAITER)
        cooks = self.selected_ids(Role.COOK)
        return ShiftData(start_at=start_at, end_at=end_at, staff_ids=waiters + cooks, assignments=assignments)

    def assign(self, table_id: int, waiter_id: int | None) -> None:
        combo = self.assign_combos[table_id]
        combo.current(self._combo_waiters[table_id].index(waiter_id))

    # ---------------------------------------------------------------- реакция на изменения

    def _staff_changed(self) -> None:
        self._rebuild_combos()
        self._update_counter()

    def _rebuild_combos(self, initial: bool = False) -> None:
        waiters = [u for u in self._staff if u.role == Role.WAITER and self.staff_vars[u.id].get()]
        for table_id, combo in self.assign_combos.items():
            if initial:
                current = self._initial.get(table_id)
            else:
                old = self._combo_waiters.get(table_id, [None])
                current = old[combo.current()] if 0 <= combo.current() < len(old) else None
            options: list[int | None] = [None] + [w.id for w in waiters]
            self._combo_waiters[table_id] = options
            combo.configure(values=[_NOT_ASSIGNED] + [w.short_name for w in waiters])
            combo.current(options.index(current) if current in options else 0)

    def _update_counter(self) -> None:
        w = len(self.selected_ids(Role.WAITER))
        c = len(self.selected_ids(Role.COOK))
        n = w + c
        ok = MIN_STAFF <= n <= MAX_STAFF and w >= 1 and c >= 1
        self.staff_counter.configure(text=f"Выбрано: {n} (официантов: {w}, поваров: {c})",
                                     style="Ok.TLabel" if ok else "Error.TLabel")

    def _update_time_hint(self) -> None:
        try:
            start_at, end_at = self.times()
        except ValueError:
            self.time_hint.configure(text="Время вводится в формате ЧЧ:ММ, например 09:00.")
            return
        hours = (end_at - start_at).total_seconds() / 3600
        text = f"Длительность: {hours:g} ч."
        if end_at.date() != start_at.date():
            text += f" Окончание на следующий день: {end_at:%d.%m.%Y %H:%M}."
        self.time_hint.configure(text=text)

    # ---------------------------------------------------------------- сохранение

    def save(self) -> None:
        try:
            data = self.data()
        except ValueError:
            messages.show_error(self, "Время начала и окончания вводится в формате ЧЧ:ММ, например 09:00.")
            return
        try:
            if self._shift is None:
                self._ctx.shifts.create_shift(self._actor, data)
                message = "Смена создана."
            else:
                self._ctx.shifts.update_shift(self._actor, self._shift.id, data)
                message = "Изменения смены сохранены."
        except ValidationError as exc:
            messages.show_error(self, exc)
            return
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, exc)
            return
        messages.show_info(self, message)
        self.accept()
