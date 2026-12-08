"""Помощники для табличных списков."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import QAbstractItemView, QDialog, QHeaderView, QTableWidget, QTableWidgetItem, QWidget

from cafe.models import OrderStatus
from cafe.ui.common.messages import show_error

ID_ROLE = Qt.ItemDataRole.UserRole

STATUS_COLORS = {
    OrderStatus.ACCEPTED: QColor("#1565c0"),
    OrderStatus.COOKING: QColor("#ef6c00"),
    OrderStatus.READY: QColor("#2e7d32"),
    OrderStatus.PAID: QColor("#757575"),
}
MUTED = QColor("#9e9e9e")
WARNING = QColor("#c62828")


@dataclass
class Row:
    id: Any
    values: Sequence[object]
    color: QColor | None = None
    bold: bool = False
    tooltip: str | None = None


def make_table(headers: Sequence[str], stretch_column: int | None = None) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(list(headers))
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    if stretch_column is not None:
        header.setSectionResizeMode(stretch_column, QHeaderView.ResizeMode.Stretch)
    else:
        header.setStretchLastSection(True)
    return table


def fill_table(table: QTableWidget, rows: Sequence[Row]) -> None:
    """Заполняет таблицу, сохраняя выделенную строку (по id)."""
    selected = selected_id(table)
    table.setRowCount(len(rows))
    reselect = -1
    for r, row in enumerate(rows):
        for c, value in enumerate(row.values):
            text = "" if value is None else str(value)
            item = QTableWidgetItem(text)
            item.setToolTip(row.tooltip or text)
            if c == 0:
                item.setData(ID_ROLE, row.id)
            if row.color is not None:
                item.setForeground(QBrush(row.color))
            if row.bold:
                font = QFont(item.font())
                font.setBold(True)
                item.setFont(font)
            table.setItem(r, c, item)
        if row.id == selected:
            reselect = r
    if reselect >= 0:
        table.selectRow(reselect)


def selected_id(table: QTableWidget) -> Any:
    model = table.selectionModel()
    if model is None:
        return None
    rows = model.selectedRows()
    if not rows:
        return None
    item = table.item(rows[0].row(), 0)
    return item.data(ID_ROLE) if item else None


def open_dialog(parent: QWidget, factory: Callable[[], QDialog]) -> int | None:
    """Создаёт диалог (он может загружать данные) и показывает его. При ошибке — сообщение."""
    try:
        dialog = factory()
    except Exception as exc:  # noqa: BLE001
        show_error(parent, exc)
        return None
    return dialog.exec()
