"""Редактор заказа: столик, количество клиентов, позиции меню."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cafe.bootstrap import AppContext
from cafe.formatting import format_money, order_number, table_label
from cafe.models import CafeTable, MenuItem, Order, User
from cafe.services.errors import ValidationError
from cafe.services.order_service import MAX_GUESTS, MAX_QUANTITY, OrderData, OrderLine
from cafe.ui.common.messages import show_error, show_info
from cafe.ui.common.tables import make_table
from cafe.ui.common.widgets import set_error_state


@dataclass
class _Line:
    menu_item_id: int
    name: str
    price_kop: int
    quantity: int


class OrderEditorWidget(QWidget):
    changed = Signal()

    def __init__(self, tables: list[CafeTable], menu: list[MenuItem], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._menu = {m.id: m for m in menu}
        self._lines: list[_Line] = []

        self.table_combo = QComboBox()
        self.set_tables(tables)
        self.guests = QSpinBox()
        self.guests.setRange(1, MAX_GUESTS)

        self.menu_combo = QComboBox()
        self.menu_combo.setMaxVisibleItems(20)
        category = None
        for item in menu:
            if item.category != category:
                if category is not None:
                    self.menu_combo.insertSeparator(self.menu_combo.count())
                category = item.category
            self.menu_combo.addItem(f"{item.category} · {item.name} — {format_money(item.price_kop)}", item.id)
        self.qty = QSpinBox()
        self.qty.setRange(1, MAX_QUANTITY)
        self.add_button = QPushButton("Добавить в заказ")
        self.add_button.clicked.connect(self._add_current)

        add_row = QHBoxLayout()
        add_row.addWidget(self.menu_combo, 1)
        add_row.addWidget(QLabel("Кол-во:"))
        add_row.addWidget(self.qty)
        add_row.addWidget(self.add_button)

        self.items_table = make_table(["Блюдо", "Цена", "Кол-во", "Сумма", ""], stretch_column=0)
        self.items_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.total_label = QLabel()
        self.total_label.setAlignment(Qt.AlignmentFlag.AlignRight)

        form = QFormLayout()
        form.addRow("Столик *", self.table_combo)
        form.addRow("Количество клиентов *", self.guests)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(QLabel("Позиции заказа *"))
        layout.addLayout(add_row)
        layout.addWidget(self.items_table, 1)
        layout.addWidget(self.total_label)
        self._refresh_items()

    # ---------------------------------------------------------------- API

    def set_tables(self, tables: list[CafeTable]) -> None:
        current = self.table_combo.currentData()
        self.table_combo.clear()
        self.table_combo.addItem("— выберите столик —", None)
        for table in tables:
            self.table_combo.addItem(table_label(table), table.id)
        index = self.table_combo.findData(current)
        self.table_combo.setCurrentIndex(max(index, 0))

    def load_order(self, order: Order) -> None:
        index = self.table_combo.findData(order.table_id)
        if index < 0:  # столик может быть не из списка (например, закреплён за другим)
            self.table_combo.addItem(table_label(order.table), order.table_id)
            index = self.table_combo.count() - 1
        self.table_combo.setCurrentIndex(index)
        self.guests.setValue(order.guests_count)
        self._lines = [
            _Line(i.menu_item_id, i.menu_item.name, i.unit_price_kop, i.quantity) for i in order.items
        ]
        self._refresh_items()

    def data(self) -> OrderData:
        return OrderData(
            table_id=self.table_combo.currentData(),
            guests_count=self.guests.value(),
            items=[OrderLine(line.menu_item_id, line.quantity) for line in self._lines],
        )

    def total_kop(self) -> int:
        return sum(line.price_kop * line.quantity for line in self._lines)

    def show_errors(self, field_errors: dict[str, str]) -> None:
        set_error_state(self.table_combo, field_errors.get("table"))
        set_error_state(self.guests, field_errors.get("guests"))
        item_errors = [m for k, m in field_errors.items() if k == "items" or k.startswith("item_")]
        set_error_state(self.items_table, "\n".join(item_errors) or None)

    # ---------------------------------------------------------------- внутреннее

    def _add_current(self) -> None:
        menu_item_id = self.menu_combo.currentData()
        if menu_item_id is None:
            return
        qty = self.qty.value()
        for line in self._lines:
            if line.menu_item_id == menu_item_id:
                line.quantity = min(line.quantity + qty, MAX_QUANTITY)
                break
        else:
            item = self._menu[menu_item_id]
            self._lines.append(_Line(item.id, item.name, item.price_kop, qty))
        self.qty.setValue(1)
        set_error_state(self.items_table, None)
        self._refresh_items()

    def _remove(self, menu_item_id: int) -> None:
        self._lines = [line for line in self._lines if line.menu_item_id != menu_item_id]
        self._refresh_items()

    def _set_quantity(self, menu_item_id: int, qty: int) -> None:
        for row, line in enumerate(self._lines):
            if line.menu_item_id == menu_item_id:
                line.quantity = qty
                self.items_table.item(row, 3).setText(format_money(line.price_kop * qty))
        self._update_total()

    def _refresh_items(self) -> None:
        table = self.items_table
        table.setRowCount(0)  # удаляет прежние виджеты в ячейках
        table.setRowCount(len(self._lines))
        for row, line in enumerate(self._lines):
            table.setItem(row, 0, QTableWidgetItem(line.name))
            table.setItem(row, 1, QTableWidgetItem(format_money(line.price_kop)))
            spin = QSpinBox()
            spin.setRange(1, MAX_QUANTITY)
            spin.setValue(line.quantity)
            spin.valueChanged.connect(lambda v, mid=line.menu_item_id: self._set_quantity(mid, v))
            table.setCellWidget(row, 2, spin)
            table.setItem(row, 3, QTableWidgetItem(format_money(line.price_kop * line.quantity)))
            remove = QPushButton("Удалить")
            remove.clicked.connect(lambda _=False, mid=line.menu_item_id: self._remove(mid))
            table.setCellWidget(row, 4, remove)
        self._update_total()

    def _update_total(self) -> None:
        self.total_label.setText(f"<b>Итого: {format_money(self.total_kop())}</b>")
        self.changed.emit()


class OrderEditDialog(QDialog):
    """Редактирование неоплаченного заказа администратором."""

    def __init__(self, ctx: AppContext, actor: User, order: Order, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._actor = actor
        self._order_id = order.id
        self.setWindowTitle(f"Редактирование заказа {order_number(order)}")

        self.editor = OrderEditorWidget(ctx.orders.list_tables(actor), ctx.orders.list_menu(actor))
        self.editor.load_order(order)
        note = QLabel("При изменении состава блюд статус заказа вернётся в «Принят».")
        note.setStyleSheet("color: #757575;")

        buttons = QDialogButtonBox()
        buttons.addButton("Сохранить", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Отмена", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.editor, 1)
        layout.addWidget(note)
        layout.addWidget(buttons)
        self.resize(760, 560)

    def _save(self) -> None:
        self.editor.show_errors({})
        try:
            result = self._ctx.orders.update_order(self._actor, self._order_id, self.editor.data())
        except ValidationError as exc:
            self.editor.show_errors(exc.field_errors)
            show_error(self, exc)
            return
        except Exception as exc:  # noqa: BLE001
            show_error(self, exc)
            return
        if result.status_reset:
            show_info(self, "Заказ сохранён. Состав блюд изменён — статус возвращён в «Принят».")
        else:
            show_info(self, "Заказ сохранён.")
        self.accept()
