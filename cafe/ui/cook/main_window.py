"""Главное окно повара: неоплаченные заказы активной смены, автообновление раз в 10 секунд."""
from __future__ import annotations

import logging

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton

from cafe.bootstrap import AppContext
from cafe.formatting import order_composition, shift_label
from cafe.models import Order, User
from cafe.ui.common.messages import UNEXPECTED_ERROR_TEXT, show_info
from cafe.services.errors import ServiceError
from cafe.ui.common.order_card import OrderCardDialog
from cafe.ui.common.tables import STATUS_COLORS, Row, fill_table, make_table, open_dialog, selected_id
from cafe.ui.role_window import RoleWindow

log = logging.getLogger(__name__)

REFRESH_INTERVAL_MS = 10_000
KITCHEN_HEADERS = ["№", "Принят", "Ждёт", "Столик", "Официант", "Клиентов", "Состав", "Статус"]


class CookMainWindow(RoleWindow):
    def __init__(self, ctx: AppContext, user: User) -> None:
        super().__init__(ctx, user, "Повар")
        self.shift_info = QLabel()
        self.shift_info.setWordWrap(True)

        open_button = QPushButton("Открыть карточку")
        open_button.clicked.connect(self.open_selected)
        refresh_button = QPushButton("Обновить")
        refresh_button.clicked.connect(self.refresh)
        self.updated_label = QLabel()
        self.updated_label.setStyleSheet("color: #757575;")

        toolbar = QHBoxLayout()
        toolbar.addWidget(open_button)
        toolbar.addWidget(refresh_button)
        toolbar.addStretch(1)
        toolbar.addWidget(self.updated_label)

        self.table = make_table(KITCHEN_HEADERS, stretch_column=6)
        self.table.doubleClicked.connect(lambda _: self.open_selected())
        hint = QLabel("Список обновляется автоматически каждые 10 секунд. "
                      "Статус заказа меняется в его карточке.")
        hint.setStyleSheet("color: #757575;")

        self.content_layout.addWidget(self.shift_info)
        self.content_layout.addLayout(toolbar)
        self.content_layout.addWidget(self.table, 1)
        self.content_layout.addWidget(hint)

        self.timer = QTimer(self)
        self.timer.setInterval(REFRESH_INTERVAL_MS)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def refresh(self) -> None:
        # ошибки показываются в строке состояния, чтобы автообновление не засыпало окнами сообщений
        try:
            view = self.ctx.orders.kitchen_view(self.user)
        except ServiceError as exc:
            self.updated_label.setText(f"<span style='color:#c62828'>{exc.message}</span>")
            return
        except Exception:  # noqa: BLE001
            log.exception("Ошибка обновления списка повара")
            self.updated_label.setText(f"<span style='color:#c62828'>{UNEXPECTED_ERROR_TEXT.splitlines()[0]}</span>")
            return

        if view.active_shift is None:
            self.shift_info.setText("<b>Сейчас нет активной смены.</b>")
        elif not view.assigned:
            self.shift_info.setText(f"Активная смена: <b>{shift_label(view.active_shift)}</b>. "
                                    "Вы не назначены на эту смену.")
        else:
            self.shift_info.setText(f"Активная смена: <b>{shift_label(view.active_shift)}</b>. "
                                    f"Неоплаченных заказов: <b>{len(view.orders)}</b>.")
        now = self.ctx.clock.now()
        fill_table(self.table, [self._row(o, now) for o in view.orders])
        self.updated_label.setText(f"Обновлено в {now:%H:%M:%S}")

    @staticmethod
    def _row(order: Order, now) -> Row:
        waiting = max(int((now - order.created_at).total_seconds() // 60), 0)
        return Row(
            order.id,
            [order.id, f"{order.created_at:%H:%M}", f"{waiting} мин", order.table.number,
             order.waiter.short_name, order.guests_count, order_composition(order), order.status.label],
            color=STATUS_COLORS[order.status],
        )

    def open_selected(self) -> None:
        order_id = selected_id(self.table)
        if order_id is None:
            show_info(self, "Выберите заказ в списке.", title="Заказы")
            return
        open_dialog(self, lambda: OrderCardDialog(self.ctx, self.user, order_id, self))
        self.refresh()
