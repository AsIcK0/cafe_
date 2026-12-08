"""Создание и изменение смены: время, состав, закрепление столиков."""
from __future__ import annotations

from datetime import timedelta

from PySide6.QtCore import QDate, Qt, QTime
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QTableWidgetItem,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from cafe.bootstrap import AppContext
from cafe.formatting import shift_label, table_label
from cafe.models import EmployeeStatus, Role, Shift, User
from cafe.services.errors import ValidationError
from cafe.services.shift_service import (
    HORIZON_DAYS,
    MAX_STAFF,
    MIN_STAFF,
    ShiftData,
    ShiftState,
    build_shift_times,
)
from cafe.ui.common.messages import show_error, show_info
from cafe.ui.common.tables import make_table

_ID = Qt.ItemDataRole.UserRole


def _qdate(d) -> QDate:
    return QDate(d.year, d.month, d.day)


class ShiftDialog(QDialog):
    def __init__(self, ctx: AppContext, actor: User, shift_id: int | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._actor = actor
        self._shift: Shift | None = ctx.shifts.get_shift(actor, shift_id) if shift_id else None
        state = ctx.shifts.state(self._shift) if self._shift else ShiftState.FUTURE
        self._read_only = state == ShiftState.FINISHED
        today = ctx.clock.today()

        # ---------------- время
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd.MM.yyyy")
        min_date = today
        if self._shift is not None:
            min_date = min(today, self._shift.start_at.date())
        self.date_edit.setDateRange(_qdate(min_date), _qdate(today + timedelta(days=HORIZON_DAYS)))
        self.start_time = QTimeEdit()
        self.end_time = QTimeEdit()
        for edit in (self.start_time, self.end_time):
            edit.setDisplayFormat("HH:mm")
        if self._shift is None:
            self.date_edit.setDate(_qdate(today))
            self.start_time.setTime(QTime(9, 0))
            self.end_time.setTime(QTime(21, 0))
        else:
            start, end = self._shift.start_at, self._shift.end_at
            self.date_edit.setDate(_qdate(start.date()))
            self.start_time.setTime(QTime(start.hour, start.minute))
            self.end_time.setTime(QTime(end.hour, end.minute))
        self.time_hint = QLabel()
        self.time_hint.setStyleSheet("color: #616161;")
        for signal in (self.date_edit.dateChanged, self.start_time.timeChanged, self.end_time.timeChanged):
            signal.connect(self._update_time_hint)

        time_box = QGroupBox("Время смены")
        time_form = QFormLayout(time_box)
        time_form.addRow("Дата начала", self.date_edit)
        time_form.addRow("Начало", self.start_time)
        time_form.addRow("Окончание", self.end_time)
        time_form.addRow("", self.time_hint)

        # ---------------- состав
        candidates = {u.id: u for u in ctx.shifts.assignable_staff(actor)}
        current_ids: set[int] = set()
        if self._shift is not None:
            for member in self._shift.staff:
                candidates.setdefault(member.user_id, member.user)  # уволенные из текущего состава
                current_ids.add(member.user_id)
        self.waiters_list = QListWidget()
        self.cooks_list = QListWidget()
        for user in sorted(candidates.values(), key=lambda u: (u.last_name, u.first_name)):
            text = user.short_name + (" — уволен" if user.status == EmployeeStatus.FIRED else "")
            item = QListWidgetItem(text)
            item.setData(_ID, user.id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if user.id in current_ids else Qt.CheckState.Unchecked)
            (self.waiters_list if user.role == Role.WAITER else self.cooks_list).addItem(item)
        self.waiters_list.itemChanged.connect(self._staff_changed)
        self.cooks_list.itemChanged.connect(self._staff_changed)
        self.staff_counter = QLabel()

        staff_box = QGroupBox(f"Состав смены (от {MIN_STAFF} до {MAX_STAFF}: минимум 1 официант и 1 повар)")
        lists = QHBoxLayout()
        for caption, widget in (("Официанты", self.waiters_list), ("Повара", self.cooks_list)):
            column = QVBoxLayout()
            column.addWidget(QLabel(f"<b>{caption}</b>"))
            column.addWidget(widget)
            lists.addLayout(column)
        staff_layout = QVBoxLayout(staff_box)
        staff_layout.addLayout(lists)
        staff_layout.addWidget(self.staff_counter)

        # ---------------- столики
        self._tables = ctx.orders.list_tables(actor)
        self._initial_assignments = (
            {a.table_id: a.waiter_id for a in self._shift.table_assignments} if self._shift else {}
        )
        self.assign_table = make_table(["Столик", "Официант"], stretch_column=1)
        self.assign_table.setRowCount(len(self._tables))
        self._combos: dict[int, QComboBox] = {}
        for row, table in enumerate(self._tables):
            self.assign_table.setItem(row, 0, QTableWidgetItem(table_label(table).removeprefix("Столик ")))
            combo = QComboBox()
            self._combos[table.id] = combo
            self.assign_table.setCellWidget(row, 1, combo)
        tables_box = QGroupBox("Закрепление столиков за официантами")
        tables_layout = QVBoxLayout(tables_box)
        tables_layout.addWidget(self.assign_table)

        # ---------------- кнопки
        buttons = QDialogButtonBox()
        if not self._read_only:
            buttons.addButton("Сохранить", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Закрыть" if self._read_only else "Отмена", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        left = QVBoxLayout()
        left.addWidget(time_box)
        left.addWidget(staff_box, 1)
        columns = QHBoxLayout()
        columns.addLayout(left, 1)
        columns.addWidget(tables_box, 1)

        layout = QVBoxLayout(self)
        if self._shift is not None:
            title = f"Смена {shift_label(self._shift)} — {state.label.lower()}"
        else:
            title = "Новая смена"
        layout.addWidget(QLabel(f"<h3>{title}</h3>"))
        if self._read_only:
            layout.addWidget(QLabel("Смена завершена и доступна только для просмотра."))
        layout.addLayout(columns, 1)
        layout.addWidget(buttons)

        self.setWindowTitle(title)
        self.resize(980, 640)
        self._rebuild_combos(initial=True)
        self._update_counter()
        self._update_time_hint()
        if self._read_only:
            for widget in (self.date_edit, self.start_time, self.end_time,
                           self.waiters_list, self.cooks_list, self.assign_table):
                widget.setEnabled(False)

    # ---------------------------------------------------------------- данные

    def _checked_ids(self, widget: QListWidget) -> list[int]:
        return [
            widget.item(i).data(_ID)
            for i in range(widget.count())
            if widget.item(i).checkState() == Qt.CheckState.Checked
        ]

    def _waiter_names(self) -> list[tuple[int, str]]:
        result = []
        for i in range(self.waiters_list.count()):
            item = self.waiters_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                result.append((item.data(_ID), item.text()))
        return result

    def data(self) -> ShiftData:
        start_at, end_at = build_shift_times(
            self.date_edit.date().toPython(), self.start_time.time().toPython(), self.end_time.time().toPython()
        )
        assignments = {
            table_id: combo.currentData()
            for table_id, combo in self._combos.items()
            if combo.currentData() is not None
        }
        return ShiftData(
            start_at=start_at,
            end_at=end_at,
            staff_ids=self._checked_ids(self.waiters_list) + self._checked_ids(self.cooks_list),
            assignments=assignments,
        )

    # ---------------------------------------------------------------- реакция на изменения

    def _staff_changed(self, _item: QListWidgetItem) -> None:
        self._rebuild_combos()
        self._update_counter()

    def _rebuild_combos(self, initial: bool = False) -> None:
        waiters = self._waiter_names()
        waiter_ids = {w for w, _ in waiters}
        for table_id, combo in self._combos.items():
            current = self._initial_assignments.get(table_id) if initial else combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("— не закреплён —", None)
            for waiter_id, name in waiters:
                combo.addItem(name, waiter_id)
            combo.setCurrentIndex(combo.findData(current) if current in waiter_ids else 0)
            combo.blockSignals(False)

    def _update_counter(self) -> None:
        w = len(self._checked_ids(self.waiters_list))
        c = len(self._checked_ids(self.cooks_list))
        n = w + c
        ok = MIN_STAFF <= n <= MAX_STAFF and w >= 1 and c >= 1
        color = "#2e7d32" if ok else "#c62828"
        self.staff_counter.setText(
            f"<span style='color:{color}'>Выбрано: {n} (официантов: {w}, поваров: {c})</span>"
        )

    def _update_time_hint(self) -> None:
        start_at, end_at = build_shift_times(
            self.date_edit.date().toPython(), self.start_time.time().toPython(), self.end_time.time().toPython()
        )
        hours = (end_at - start_at).total_seconds() / 3600
        text = f"Длительность: {hours:g} ч."
        if end_at.date() != start_at.date():
            text += f" Окончание на следующий день: {end_at:%d.%m.%Y %H:%M}."
        self.time_hint.setText(text)

    # ---------------------------------------------------------------- сохранение

    def _save(self) -> None:
        try:
            if self._shift is None:
                self._ctx.shifts.create_shift(self._actor, self.data())
                message = "Смена создана."
            else:
                self._ctx.shifts.update_shift(self._actor, self._shift.id, self.data())
                message = "Изменения смены сохранены."
        except ValidationError as exc:
            show_error(self, exc)
            return
        except Exception as exc:  # noqa: BLE001
            show_error(self, exc)
            return
        show_info(self, message)
        self.accept()
