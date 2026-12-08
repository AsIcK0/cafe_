from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from cafe.models import CafeTable


class TableRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, table_id: int) -> CafeTable | None:
        return self.session.get(CafeTable, table_id)

    def get_by_number(self, number: int) -> CafeTable | None:
        return self.session.scalars(select(CafeTable).where(CafeTable.number == number)).first()

    def list_all(self) -> list[CafeTable]:
        return list(self.session.scalars(select(CafeTable).order_by(CafeTable.number)))

    def add(self, table: CafeTable) -> CafeTable:
        self.session.add(table)
        return table
