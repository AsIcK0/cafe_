from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from cafe.models.base import Base, enum_type
from cafe.models.enums import EmployeeStatus, Role


class User(Base):
    """Сотрудник кафе (учётная запись и личная карточка)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    last_name: Mapped[str] = mapped_column(String(100))
    first_name: Mapped[str] = mapped_column(String(100))
    middle_name: Mapped[str | None] = mapped_column(String(100))
    no_middle_name: Mapped[bool] = mapped_column(Boolean, default=False)
    birth_date: Mapped[date] = mapped_column(Date)
    phone: Mapped[str] = mapped_column(String(20))
    address: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(enum_type(Role, "role"))
    hire_date: Mapped[date] = mapped_column(Date)
    login: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(60))
    status: Mapped[EmployeeStatus] = mapped_column(
        enum_type(EmployeeStatus, "employee_status"), default=EmployeeStatus.ACTIVE
    )
    photo_path: Mapped[str] = mapped_column(String(255))
    contract_path: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime)

    __table_args__ = (
        CheckConstraint("length(trim(last_name)) > 0", name="last_name_not_empty"),
        CheckConstraint("length(trim(first_name)) > 0", name="first_name_not_empty"),
        CheckConstraint(
            "(no_middle_name AND middle_name IS NULL) OR "
            "(NOT no_middle_name AND middle_name IS NOT NULL AND length(trim(middle_name)) > 0)",
            name="middle_name_consistent",
        ),
        CheckConstraint("length(trim(phone)) > 0", name="phone_not_empty"),
        CheckConstraint("length(trim(address)) > 0", name="address_not_empty"),
        CheckConstraint("length(trim(login)) > 0", name="login_not_empty"),
        CheckConstraint("length(photo_path) > 0", name="photo_required"),
        CheckConstraint("length(contract_path) > 0", name="contract_required"),
    )

    @property
    def full_name(self) -> str:
        return " ".join(p for p in (self.last_name, self.first_name, self.middle_name) if p)

    @property
    def short_name(self) -> str:
        """Фамилия И. О."""
        result = f"{self.last_name} {self.first_name[:1]}."
        if self.middle_name:
            result += f" {self.middle_name[:1]}."
        return result

    @property
    def is_active(self) -> bool:
        return self.status == EmployeeStatus.ACTIVE

    def __repr__(self) -> str:
        return f"<User {self.id} {self.login} {self.role}>"
