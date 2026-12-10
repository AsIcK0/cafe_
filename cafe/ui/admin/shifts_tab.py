"""Раздел «Смены»."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.formatting import shift_label
from cafe.models import Role, Shift, User
from cafe.services.shift_service import ShiftState, composition_problems
from cafe.ui.admin.shift_dialog import ShiftDialog
from cafe.ui.common import messages
from cafe.ui.common.widgets import MUTED, WARNING, ReadOnlyText, Row, Table, button_row


def staff_text(shift: Shift) -> str:
    waiters = [m.user.short_name for m in shift.staff if m.user.role == Role.WAITER]
    cooks = [m.user.short_name for m in shift.staff if m.user.role == Role.COOK]
    return f"Официанты: {', '.join(waiters) or '—'}; повара: {', '.join(cooks) or '—'}"


def assignments_text(shift: Shift) -> str:
    by_waiter: dict[str, list[int]] = {}
    for a in shift.table_assignments:
        by_waiter.setdefault(a.waiter.short_name, []).append(a.table.number)
    if not by_waiter:
        return "—"
    return "; ".join(f"{name}: " + ", ".join(f"№{n}" for n in sorted(nums)) for name, nums in by_waiter.items())


class ShiftsTab(ttk.Frame):
    def __init__(self, parent: tk.Misc, ctx: AppContext, user: User) -> None:
        super().__init__(parent, padding=6)
        self.ctx = ctx
        self.user = user
        self._shifts: dict[int, Shift] = {}
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 6))
        button_row(toolbar, [("Новая смена", self.create_shift), ("Открыть / изменить", self.open_selected),
                             ("Удалить", self.delete_selected), ("Обновить", self.refresh)], side="left").pack(side="left")
        self.active_label = ttk.Label(toolbar)
        self.active_label.pack(side="right")

        panes = ttk.PanedWindow(self, orient="vertical")
        panes.pack(fill="both", expand=True)
        self.table = Table(panes, [("Дата", 85), ("Начало", 60), ("Окончание", 95), ("Состояние", 110),
                                   ("Чел.", 45), ("Состав", 340), ("Столики", 260), ("Замечания", 220)],
                           stretch=5, height=12)
        self.details = ReadOnlyText(panes, height=9)
        panes.add(self.table, weight=3)
        panes.add(self.details, weight=1)
        self.table.on_activate(self.open_selected)
        self.table.on_select(self._show_details)
        self.refresh()

    def refresh(self) -> None:
        shifts = messages.run_safely(self, self.ctx.shifts.list_shifts, self.user)
        if shifts is None:
            return
        self._shifts = {s.id: s for s in shifts}
        rows = []
        active_text = "Активной смены сейчас нет"
        for s in shifts:
            state = self.ctx.shifts.state(s)
            problems = composition_problems(m.user for m in s.staff)
            end = f"{s.end_at:%H:%M}" + (f" ({s.end_at:%d.%m})" if s.end_at.date() != s.start_at.date() else "")
            if state == ShiftState.ACTIVE:
                active_text = f"Активная смена: {shift_label(s)}"
            color = WARNING if problems and state != ShiftState.FINISHED else MUTED if state == ShiftState.FINISHED else None
            rows.append(Row(s.id, [f"{s.start_at:%d.%m.%Y}", f"{s.start_at:%H:%M}", end, state.label, len(s.staff),
                                   staff_text(s), assignments_text(s), "; ".join(problems)],
                            color=color, bold=state == ShiftState.ACTIVE))
        self.table.fill(rows)
        self.active_label.configure(text=active_text)
        self._show_details()

    def _show_details(self) -> None:
        shift = self._shifts.get(self.table.selected_id())
        if shift is None:
            self.details.set_parts([("Выберите смену, чтобы увидеть состав и закрепление столиков.", None)])
            return
        state = self.ctx.shifts.state(shift)
        parts: list[tuple[str, str | None]] = [(f"Смена {shift_label(shift)} — {state.label.lower()}\n", "title")]
        problems = composition_problems(m.user for m in shift.staff)
        if problems:
            parts.append((f"Нарушены правила состава: {'; '.join(problems)}.\n", "warning"))
        tables_by_waiter: dict[int, list[int]] = {}
        for a in shift.table_assignments:
            tables_by_waiter.setdefault(a.waiter_id, []).append(a.table.number)
        for m in sorted(shift.staff, key=lambda m: (m.user.role != Role.WAITER, m.user.last_name)):
            line = f"{m.user.full_name} — {m.user.role.label.lower()}"
            if m.user.role == Role.WAITER:
                numbers = sorted(tables_by_waiter.get(m.user_id, []))
                line += ", столики: " + (", ".join(f"№{n}" for n in numbers) or "—")
            parts.append((line + "\n", None))
        self.details.set_parts(parts)

    def create_shift(self) -> None:
        dialog = messages.run_safely(self, ShiftDialog, self, self.ctx, self.user, None)
        if dialog is not None:
            dialog.show()
        self.refresh()

    def open_selected(self) -> None:
        shift_id = self.table.selected_id()
        if shift_id is None:
            messages.show_info(self, "Выберите смену в списке.", title="Смены")
            return
        dialog = messages.run_safely(self, ShiftDialog, self, self.ctx, self.user, shift_id)
        if dialog is not None:
            dialog.show()
        self.refresh()

    def delete_selected(self) -> None:
        shift = self._shifts.get(self.table.selected_id())
        if shift is None:
            messages.show_info(self, "Выберите смену в списке.", title="Смены")
            return
        if not messages.confirm(self, f"Удалить смену {shift_label(shift)}?", title="Удаление смены"):
            return
        messages.run_safely(self, self.ctx.shifts.delete_shift, self.user, shift.id)
        self.refresh()
