from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from cafe.models import MenuItem


class MenuRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, item_id: int) -> MenuItem | None:
        return self.session.get(MenuItem, item_id)

    def get_by_name(self, name: str) -> MenuItem | None:
        return self.session.scalars(select(MenuItem).where(MenuItem.name == name)).first()

    def list_active(self) -> list[MenuItem]:
        stmt = select(MenuItem).where(MenuItem.is_active).order_by(MenuItem.category, MenuItem.name)
        return list(self.session.scalars(stmt))

    def add(self, item: MenuItem) -> MenuItem:
        self.session.add(item)
        return item
