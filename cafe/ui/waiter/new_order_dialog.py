"""Создание заказа официантом."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout, QWidget

from cafe.bootstrap import AppContext
from cafe.formatting import order_number, shift_label
from cafe.models import CafeTable, Shift, User
from cafe.services.errors import ValidationError
from cafe.ui.common.messages import show_error, show_info
from cafe.ui.common.order_editor import OrderEditorWidget


class NewOrderDialog(QDialog):
    def __init__(
        self, ctx: AppContext, actor: User, shift: Shift, tables: list[CafeTable], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._actor = actor
        self.created_order_id: int | None = None
        self.setWindowTitle("Новый заказ")

        self.editor = OrderEditorWidget(tables, ctx.orders.list_menu(actor))
        if len(tables) == 1:
            self.editor.table_combo.setCurrentIndex(1)

        buttons = QDialogButtonBox()
        buttons.addButton("Создать заказ", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Отмена", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"<h3>Новый заказ</h3>Смена {shift_label(shift)}. "
                                "Доступны только закреплённые за вами столики."))
        layout.addWidget(self.editor, 1)
        layout.addWidget(buttons)
        self.resize(760, 560)

    def _save(self) -> None:
        self.editor.show_errors({})
        try:
            order = self._ctx.orders.create_order(self._actor, self.editor.data())
        except ValidationError as exc:
            self.editor.show_errors(exc.field_errors)
            show_error(self, exc)
            return
        except Exception as exc:  # noqa: BLE001
            show_error(self, exc)
            return
        self.created_order_id = order.id
        show_info(self, f"Заказ {order_number(order)} создан. Статус: «{order.status.label}».")
        self.accept()
