"""Раздел «Смены»."""
from __future__ import annotations

from html import escape

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSplitter, QTextBrowser, QVBoxLayout, QWidget
from PySide6.QtCore import Qt

from cafe.bootstrap import AppContext
from cafe.formatting import shift_label
from cafe.models import Role, Shift, User
from cafe.services.shift_service import ShiftState, composition_problems
from cafe.ui.admin.shift_dialog import ShiftDialog
from cafe.ui.common.messages import confirm, run_safely, show_info
from cafe.ui.common.tables import MUTED, WARNING, Row, fill_table, make_table, open_dialog, selected_id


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
    return "; ".join(
        f"{name}: " + ", ".join(f"№{n}" for n in sorted(numbers)) for name, numbers in by_waiter.items()
    )


class ShiftsTab(QWidget):
    def __init__(self, ctx: AppContext, user: User) -> None:
        super().__init__()
        self.ctx = ctx
        self.user = user
        self._shifts: dict[int, Shift] = {}

        new_button = QPushButton("Новая смена")
        new_button.clicked.connect(self.create_shift)
        open_button = QPushButton("Открыть / изменить")
        open_button.clicked.connect(self.open_selected)
        delete_button = QPushButton("Удалить")
        delete_button.clicked.connect(self.delete_selected)
        refresh_button = QPushButton("Обновить")
        refresh_button.clicked.connect(self.refresh)
        self.active_label = QLabel()

        toolbar = QHBoxLayout()
        for button in (new_button, open_button, delete_button, refresh_button):
            toolbar.addWidget(button)
        toolbar.addStretch(1)
        toolbar.addWidget(self.active_label)

        self.table = make_table(
            ["Дата", "Начало", "Окончание", "Состояние", "Чел.", "Состав", "Столики", "Замечания"],
            stretch_column=5,
        )
        self.table.doubleClicked.connect(lambda _: self.open_selected())
        self.table.itemSelectionChanged.connect(self._show_details)
        self.details = QTextBrowser()

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.table)
        splitter.addWidget(self.details)
        splitter.setSizes([420, 220])

        layout = QVBoxLayout(self)
        layout.addLayout(toolbar)
        layout.addWidget(splitter, 1)
        self.refresh()

    def refresh(self) -> None:
        shifts = run_safely(self, self.ctx.shifts.list_shifts, self.user)
        if shifts is None:
            return
        self._shifts = {s.id: s for s in shifts}
        rows = []
        active_label = "Активной смены сейчас нет"
        for s in shifts:
            state = self.ctx.shifts.state(s)
            problems = composition_problems(m.user for m in s.staff)
            end = f"{s.end_at:%H:%M}" + (f" ({s.end_at:%d.%m})" if s.end_at.date() != s.start_at.date() else "")
            if state == ShiftState.ACTIVE:
                active_label = f"Активная смена: {shift_label(s)}"
            rows.append(Row(
                s.id,
                [f"{s.start_at:%d.%m.%Y}", f"{s.start_at:%H:%M}", end, state.label, len(s.staff),
                 staff_text(s), assignments_text(s), "; ".join(problems)],
                color=WARNING if problems and state != ShiftState.FINISHED
                else MUTED if state == ShiftState.FINISHED else None,
                bold=state == ShiftState.ACTIVE,
            ))
        fill_table(self.table, rows)
        self.active_label.setText(active_label)
        self._show_details()

    def _show_details(self) -> None:
        shift = self._shifts.get(selected_id(self.table))
        if shift is None:
            self.details.setHtml("<i>Выберите смену, чтобы увидеть состав и закрепление столиков.</i>")
            return
        state = self.ctx.shifts.state(shift)
        html = [f"<h3>Смена {escape(shift_label(shift))} — {state.label.lower()}</h3>"]
        problems = composition_problems(m.user for m in shift.staff)
        if problems:
            html.append(f"<p style='color:#c62828'>Нарушены правила состава: {escape('; '.join(problems))}.</p>")
        html.append("<table cellpadding='3'><tr><th align='left'>Сотрудник</th><th align='left'>Роль</th>"
                    "<th align='left'>Столики</th></tr>")
        tables_by_waiter: dict[int, list[int]] = {}
        for a in shift.table_assignments:
            tables_by_waiter.setdefault(a.waiter_id, []).append(a.table.number)
        for m in sorted(shift.staff, key=lambda m: (m.user.role != Role.WAITER, m.user.last_name)):
            tables = ", ".join(f"№{n}" for n in sorted(tables_by_waiter.get(m.user_id, []))) or "—"
            if m.user.role != Role.WAITER:
                tables = ""
            html.append(f"<tr><td>{escape(m.user.full_name)}</td><td>{m.user.role.label}</td><td>{tables}</td></tr>")
        html.append("</table>")
        self.details.setHtml("".join(html))

    def create_shift(self) -> None:
        open_dialog(self, lambda: ShiftDialog(self.ctx, self.user, None, self))
        self.refresh()

    def open_selected(self) -> None:
        shift_id = selected_id(self.table)
        if shift_id is None:
            show_info(self, "Выберите смену в списке.", title="Смены")
            return
        open_dialog(self, lambda: ShiftDialog(self.ctx, self.user, shift_id, self))
        self.refresh()

    def delete_selected(self) -> None:
        shift = self._shifts.get(selected_id(self.table))
        if shift is None:
            show_info(self, "Выберите смену в списке.", title="Смены")
            return
        if not confirm(self, f"Удалить смену {shift_label(shift)}?", yes_text="Удалить"):
            return
        run_safely(self, self.ctx.shifts.delete_shift, self.user, shift.id)
        self.refresh()
