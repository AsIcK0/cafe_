from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from cafe.db import date_from_db, date_to_db, dt_from_db, dt_to_db
from cafe.models import EmployeeStatus, Role, User

_COLUMNS = (
    "id, last_name, first_name, middle_name, no_middle_name, birth_date, phone, address, role, "
    "hire_date, login, password_hash, status, photo_path, contract_path, created_at"
)


def _user(row: sqlite3.Row) -> User:
    return User(
        id=row["id"],
        last_name=row["last_name"],
        first_name=row["first_name"],
        middle_name=row["middle_name"],
        no_middle_name=bool(row["no_middle_name"]),
        birth_date=date_from_db(row["birth_date"]),
        phone=row["phone"],
        address=row["address"],
        role=Role(row["role"]),
        hire_date=date_from_db(row["hire_date"]),
        login=row["login"],
        password_hash=row["password_hash"],
        status=EmployeeStatus(row["status"]),
        photo_path=row["photo_path"],
        contract_path=row["contract_path"],
        created_at=dt_from_db(row["created_at"]),
    )


def _values(user: User) -> dict:
    return {
        "last_name": user.last_name,
        "first_name": user.first_name,
        "middle_name": user.middle_name,
        "no_middle_name": int(user.no_middle_name),
        "birth_date": date_to_db(user.birth_date),
        "phone": user.phone,
        "address": user.address,
        "role": user.role.value,
        "hire_date": date_to_db(user.hire_date),
        "login": user.login,
        "password_hash": user.password_hash,
        "status": user.status.value,
        "photo_path": user.photo_path,
        "contract_path": user.contract_path,
        "created_at": dt_to_db(user.created_at),
    }


class UserRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def get(self, user_id: int) -> User | None:
        row = self.conn.execute(f"SELECT {_COLUMNS} FROM users WHERE id = ?", (user_id,)).fetchone()
        return _user(row) if row else None

    def get_many(self, ids: Iterable[int]) -> dict[int, User]:
        ids = list(set(ids))
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        rows = self.conn.execute(f"SELECT {_COLUMNS} FROM users WHERE id IN ({marks})", ids)
        return {row["id"]: _user(row) for row in rows}

    def get_by_login(self, login: str) -> User | None:
        row = self.conn.execute(
            f"SELECT {_COLUMNS} FROM users WHERE login = ? COLLATE NOCASE", (login.strip(),)
        ).fetchone()
        return _user(row) if row else None

    def login_exists(self, login: str, exclude_id: int | None = None) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM users WHERE login = ? COLLATE NOCASE AND id IS NOT ?",
            (login.strip(), exclude_id),
        ).fetchone()
        return row is not None

    def count(self) -> int:
        return self.conn.execute("SELECT count(*) FROM users").fetchone()[0]

    def count_active_admins(self) -> int:
        return self.conn.execute(
            "SELECT count(*) FROM users WHERE role = ? AND status = ?",
            (Role.ADMIN.value, EmployeeStatus.ACTIVE.value),
        ).fetchone()[0]

    def list_all(self) -> list[User]:
        rows = self.conn.execute(f"SELECT {_COLUMNS} FROM users ORDER BY last_name, first_name, id")
        return [_user(row) for row in rows]

    def list_active_by_roles(self, roles: list[Role]) -> list[User]:
        marks = ",".join("?" * len(roles))
        rows = self.conn.execute(
            f"SELECT {_COLUMNS} FROM users WHERE role IN ({marks}) AND status = ? "
            "ORDER BY last_name, first_name",
            [r.value for r in roles] + [EmployeeStatus.ACTIVE.value],
        )
        return [_user(row) for row in rows]

    def add(self, user: User) -> User:
        values = _values(user)
        cols = ", ".join(values)
        marks = ", ".join(f":{k}" for k in values)
        cur = self.conn.execute(f"INSERT INTO users ({cols}) VALUES ({marks})", values)
        user.id = cur.lastrowid
        return user

    def update(self, user: User) -> None:
        values = _values(user)
        assignments = ", ".join(f"{k} = :{k}" for k in values)
        self.conn.execute(f"UPDATE users SET {assignments} WHERE id = :id", {**values, "id": user.id})
