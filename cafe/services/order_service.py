"""Заказы: просмотр, редактирование, справочники меню и столиков."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from cafe.db import SessionFactory
from cafe.models import CafeTable, MenuItem, Order, OrderItem, OrderStatus, Role, Shift, User
from cafe.repositories import MenuRepository, OrderRepository, ShiftRepository, TableRepository
from cafe.services.clock import Clock
from cafe.services.errors import BusinessRuleError, NotFoundError, PermissionDenied, ValidationError
from cafe.services.order_status import is_allowed
from cafe.services.permissions import Action, require

UNPAID = (OrderStatus.ACCEPTED, OrderStatus.COOKING, OrderStatus.READY)

log = logging.getLogger(__name__)

MAX_GUESTS = 50
MAX_QUANTITY = 99


@dataclass
class OrderLine:
    menu_item_id: int
    quantity: int


@dataclass
class OrderData:
    table_id: int | None
    guests_count: int
    items: list[OrderLine] = field(default_factory=list)

    def quantities(self) -> dict[int, int]:
        """Позиции, объединённые по блюду: {menu_item_id: количество}."""
        result: dict[int, int] = {}
        for line in self.items:
            result[line.menu_item_id] = result.get(line.menu_item_id, 0) + line.quantity
        return result


@dataclass
class UpdateResult:
    order: Order
    status_reset: bool


@dataclass
class WaiterView:
    """Данные главного окна официанта."""

    active_shift: Shift | None
    assigned: bool               # официант в составе активной смены
    my_tables: list[CafeTable]   # столики, закреплённые за ним в активной смене
    orders: list[Order]          # все заказы активной смены + свои неоплаченные из прошлых смен


@dataclass
class KitchenView:
    """Данные главного окна повара."""

    active_shift: Shift | None
    assigned: bool
    orders: list[Order]          # неоплаченные заказы активной смены


class OrderService:
    def __init__(self, session_factory: SessionFactory, clock: Clock) -> None:
        self._sf = session_factory
        self._clock = clock

    # ------------------------------------------------------------------ справочники

    def list_menu(self, actor: User) -> list[MenuItem]:
        with self._sf() as session:
            require(session, actor, Action.VIEW_ORDER)
            return MenuRepository(session).list_active()

    def list_tables(self, actor: User) -> list[CafeTable]:
        with self._sf() as session:
            require(session, actor, Action.VIEW_ORDER)
            return TableRepository(session).list_all()

    # ------------------------------------------------------------------ администратор

    def list_all_orders(
        self, actor: User, shift_id: int | None = None, status: OrderStatus | None = None
    ) -> list[Order]:
        with self._sf() as session:
            require(session, actor, Action.VIEW_ALL_ORDERS)
            return OrderRepository(session).list(
                shift_id=shift_id, statuses=[status] if status else None
            )

    def get_order(self, actor: User, order_id: int) -> Order:
        with self._sf() as session:
            user = require(session, actor, Action.VIEW_ORDER)
            order = self._get(session, order_id)
            self._check_can_view(session, user, order)
            return order

    def update_order(self, actor: User, order_id: int, data: OrderData) -> UpdateResult:
        """Редактирование неоплаченного заказа администратором.

        Если изменился состав блюд (набор или количество), статус возвращается в «принят».
        """
        with self._sf.begin() as session:
            admin = require(session, actor, Action.EDIT_ORDER)
            order = self._get(session, order_id)
            if order.status == OrderStatus.PAID:
                raise BusinessRuleError("Оплаченный заказ изменить нельзя.")
            wanted = self._validate(session, data, existing=order)

            before = {item.menu_item_id: item.quantity for item in order.items}
            order.table_id = data.table_id
            order.guests_count = data.guests_count
            self._apply_items(session, order, wanted)
            status_reset = before != wanted and order.status != OrderStatus.ACCEPTED
            if before != wanted:
                order.status = OrderStatus.ACCEPTED
            order.updated_at = self._clock.now()
            session.flush()
            log.info("%s изменил заказ %d (сброс статуса: %s)", admin.login, order.id, status_reset)
        return UpdateResult(order=self._reload(order_id), status_reset=status_reset)

    # ------------------------------------------------------------------ официант

    def waiter_view(self, actor: User) -> WaiterView:
        with self._sf() as session:
            waiter = require(session, actor, Action.WAITER_ORDERS)
            active = ShiftRepository(session).find_active(self._clock.now())
            repo = OrderRepository(session)
            orders: dict[int, Order] = {}
            if active is not None:
                for order in repo.list(shift_id=active.id):
                    orders[order.id] = order
            for order in repo.list(waiter_id=waiter.id, statuses=UNPAID):
                orders.setdefault(order.id, order)
            assigned = active is not None and any(m.user_id == waiter.id for m in active.staff)
            my_tables = (
                sorted((a.table for a in active.table_assignments if a.waiter_id == waiter.id),
                       key=lambda t: t.number)
                if active is not None else []
            )
            ordered = sorted(orders.values(), key=lambda o: (o.created_at, o.id), reverse=True)
            return WaiterView(active, assigned, my_tables, ordered)

    def create_order(self, actor: User, data: OrderData) -> Order:
        """Создание заказа официантом: только в активной смене и только для своих столиков."""
        with self._sf.begin() as session:
            waiter = require(session, actor, Action.CREATE_ORDER)
            now = self._clock.now()
            active = ShiftRepository(session).find_active(now)
            if active is None:
                raise BusinessRuleError("Сейчас нет активной смены — создать заказ нельзя.")
            if not any(m.user_id == waiter.id for m in active.staff):
                raise BusinessRuleError("Вы не назначены на текущую смену — создать заказ нельзя.")
            wanted = self._validate(session, data, existing=None)
            my_table_ids = {a.table_id for a in active.table_assignments if a.waiter_id == waiter.id}
            if data.table_id not in my_table_ids:
                table = TableRepository(session).get(data.table_id) if data.table_id else None
                number = f"№ {table.number} " if table else ""
                raise ValidationError.from_fields(
                    {"table": f"Столик {number}не закреплён за вами в текущей смене."}
                )
            order = Order(
                shift_id=active.id,
                waiter_id=waiter.id,
                table_id=data.table_id,
                guests_count=data.guests_count,
                status=OrderStatus.ACCEPTED,
                created_at=now,
                updated_at=now,
            )
            OrderRepository(session).add(order)
            self._apply_items(session, order, wanted)
            log.info("%s создал заказ %d (столик %s)", waiter.login, order.id, data.table_id)
            order_id = order.id
        return self._reload(order_id)

    # ------------------------------------------------------------------ повар

    def kitchen_view(self, actor: User) -> KitchenView:
        with self._sf() as session:
            cook = require(session, actor, Action.KITCHEN)
            active = ShiftRepository(session).find_active(self._clock.now())
            if active is None:
                return KitchenView(None, False, [])
            assigned = any(m.user_id == cook.id for m in active.staff)
            orders = OrderRepository(session).list(shift_id=active.id, statuses=UNPAID) if assigned else []
            orders.sort(key=lambda o: (o.created_at, o.id))  # старые заказы — первыми
            return KitchenView(active, assigned, orders)

    def change_status(self, actor: User, order_id: int, new_status: OrderStatus) -> Order:
        """Смена статуса поваром: принят → готовится → готов. Оплата — только через ПКО."""
        with self._sf.begin() as session:
            user = require(session, actor, Action.VIEW_ORDER)
            order = self._get(session, order_id)
            if new_status == OrderStatus.PAID:
                raise BusinessRuleError("Перевести заказ в «оплачен» можно только оформлением ПКО.")
            if not is_allowed(order.status, new_status, user.role):
                raise BusinessRuleError(
                    f"Переход «{order.status.label}» → «{new_status.label}» запрещён"
                    f" для роли «{user.role.label}»."
                )
            # переходы кухни выполняет повар активной смены, в которую он назначен
            active = ShiftRepository(session).find_active(self._clock.now())
            if active is None or order.shift_id != active.id:
                raise BusinessRuleError("Статус можно менять только у заказов активной смены.")
            if not any(m.user_id == user.id for m in active.staff):
                raise PermissionDenied("Вы не назначены на текущую смену.")
            old = order.status
            order.status = new_status
            order.updated_at = self._clock.now()
            session.flush()
            log.info("%s: заказ %d %s → %s", user.login, order.id, old, new_status)
        return self._reload(order_id)

    # ------------------------------------------------------------------ внутреннее

    def _get(self, session: Session, order_id: int) -> Order:
        order = OrderRepository(session).get(order_id)
        if order is None:
            raise NotFoundError("Заказ не найден.")
        return order

    def _reload(self, order_id: int) -> Order:
        with self._sf() as session:
            return self._get(session, order_id)

    def _check_can_view(self, session: Session, user: User, order: Order) -> None:
        """Администратор видит все заказы; официант — свои и заказы активной смены;
        повар — заказы активной смены."""
        if user.role == Role.ADMIN:
            return
        if user.role == Role.WAITER and order.waiter_id == user.id:
            return
        active = ShiftRepository(session).find_active(self._clock.now())
        if active is not None and order.shift_id == active.id:
            return
        raise PermissionDenied("Нет доступа к этому заказу.")

    def _validate(self, session: Session, data: OrderData, existing: Order | None) -> dict[int, int]:
        e: dict[str, str] = {}
        if data.table_id is None:
            e["table"] = "Выберите столик."
        elif TableRepository(session).get(data.table_id) is None:
            e["table"] = "Столик не найден."
        if not 1 <= data.guests_count <= MAX_GUESTS:
            e["guests"] = f"Количество клиентов: от 1 до {MAX_GUESTS}."

        wanted = data.quantities()
        current_ids = {item.menu_item_id for item in existing.items} if existing else set()
        if not wanted:
            e["items"] = "Добавьте хотя бы одну позицию из меню."
        menu = MenuRepository(session)
        for line in data.items:
            if line.quantity < 1:
                e["items"] = "Количество каждой позиции должно быть не меньше 1."
        for menu_item_id, qty in wanted.items():
            item = menu.get(menu_item_id)
            if item is None or (not item.is_active and menu_item_id not in current_ids):
                e[f"item_{menu_item_id}"] = "Позиция меню недоступна."
            elif qty > MAX_QUANTITY:
                e[f"item_{menu_item_id}"] = f"{item.name}: не больше {MAX_QUANTITY} порций."
        if e:
            raise ValidationError.from_fields(e)
        return wanted

    def _apply_items(self, session: Session, order: Order, wanted: dict[int, int]) -> None:
        """Цена уже заказанных блюд сохраняется; новые позиции получают текущую цену меню."""
        menu = MenuRepository(session)
        for item in list(order.items):
            if item.menu_item_id not in wanted:
                order.items.remove(item)
            else:
                item.quantity = wanted[item.menu_item_id]
        session.flush()
        present = {item.menu_item_id for item in order.items}
        for menu_item_id, qty in wanted.items():
            if menu_item_id not in present:
                menu_item = menu.get(menu_item_id)
                assert menu_item is not None
                order.items.append(
                    OrderItem(menu_item_id=menu_item_id, quantity=qty, unit_price_kop=menu_item.price_kop)
                )
        session.flush()
