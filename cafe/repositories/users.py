from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cafe.models import EmployeeStatus, Role, User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, user_id: int) -> User | None:
        return self.session.get(User, user_id)

    def get_by_login(self, login: str) -> User | None:
        stmt = select(User).where(func.lower(User.login) == login.strip().lower())
        return self.session.scalars(stmt).first()

    def login_exists(self, login: str, exclude_id: int | None = None) -> bool:
        stmt = select(User.id).where(func.lower(User.login) == login.strip().lower())
        if exclude_id is not None:
            stmt = stmt.where(User.id != exclude_id)
        return self.session.scalars(stmt).first() is not None

    def count(self) -> int:
        return self.session.scalar(select(func.count()).select_from(User)) or 0

    def count_active_admins(self) -> int:
        stmt = (
            select(func.count())
            .select_from(User)
            .where(User.role == Role.ADMIN, User.status == EmployeeStatus.ACTIVE)
        )
        return self.session.scalar(stmt) or 0

    def list_all(self) -> list[User]:
        stmt = select(User).order_by(User.last_name, User.first_name, User.id)
        return list(self.session.scalars(stmt))

    def list_active_by_roles(self, roles: list[Role]) -> list[User]:
        stmt = (
            select(User)
            .where(User.role.in_(roles), User.status == EmployeeStatus.ACTIVE)
            .order_by(User.last_name, User.first_name)
        )
        return list(self.session.scalars(stmt))

    def add(self, user: User) -> User:
        self.session.add(user)
        self.session.flush()
        return user
