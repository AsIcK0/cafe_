"""БД SQLite через стандартный модуль sqlite3: схема, соединение, транзакции."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY,
    last_name       TEXT    NOT NULL CHECK (length(trim(last_name)) > 0),
    first_name      TEXT    NOT NULL CHECK (length(trim(first_name)) > 0),
    middle_name     TEXT,
    no_middle_name  INTEGER NOT NULL DEFAULT 0 CHECK (no_middle_name IN (0, 1)),
    birth_date      TEXT    NOT NULL,
    phone           TEXT    NOT NULL CHECK (length(trim(phone)) > 0),
    address         TEXT    NOT NULL CHECK (length(trim(address)) > 0),
    role            TEXT    NOT NULL CHECK (role IN ('admin', 'waiter', 'cook')),
    hire_date       TEXT    NOT NULL,
    login           TEXT    NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(login)) > 0),
    password_hash   TEXT    NOT NULL,
    status          TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'fired')),
    photo_path      TEXT    NOT NULL CHECK (length(photo_path) > 0),
    contract_path   TEXT    NOT NULL CHECK (length(contract_path) > 0),
    created_at      TEXT    NOT NULL,
    CHECK ((no_middle_name = 1 AND middle_name IS NULL)
        OR (no_middle_name = 0 AND middle_name IS NOT NULL AND length(trim(middle_name)) > 0))
);

CREATE TABLE IF NOT EXISTS shifts (
    id              INTEGER PRIMARY KEY,
    start_at        TEXT    NOT NULL,
    end_at          TEXT    NOT NULL,
    created_by_id   INTEGER NOT NULL REFERENCES users (id),
    created_at      TEXT    NOT NULL,
    CHECK (end_at > start_at)
);
CREATE INDEX IF NOT EXISTS ix_shifts_start_at ON shifts (start_at);

CREATE TABLE IF NOT EXISTS shift_staff (
    shift_id        INTEGER NOT NULL REFERENCES shifts (id) ON DELETE CASCADE,
    user_id         INTEGER NOT NULL REFERENCES users (id),
    PRIMARY KEY (shift_id, user_id)
);

CREATE TABLE IF NOT EXISTS tables (
    id              INTEGER PRIMARY KEY,
    number          INTEGER NOT NULL UNIQUE CHECK (number > 0),
    seats           INTEGER NOT NULL CHECK (seats > 0)
);

CREATE TABLE IF NOT EXISTS table_assignments (
    id              INTEGER PRIMARY KEY,
    shift_id        INTEGER NOT NULL REFERENCES shifts (id) ON DELETE CASCADE,
    table_id        INTEGER NOT NULL REFERENCES tables (id),
    waiter_id       INTEGER NOT NULL REFERENCES users (id),
    -- официант должен входить в состав этой смены
    FOREIGN KEY (shift_id, waiter_id) REFERENCES shift_staff (shift_id, user_id) ON DELETE CASCADE,
    -- один столик в смене закреплён только за одним официантом
    UNIQUE (shift_id, table_id)
);

CREATE TABLE IF NOT EXISTS menu_items (
    id              INTEGER PRIMARY KEY,
    name            TEXT    NOT NULL UNIQUE CHECK (length(trim(name)) > 0),
    category        TEXT    NOT NULL,
    price_kop       INTEGER NOT NULL CHECK (price_kop > 0),
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS orders (
    id              INTEGER PRIMARY KEY,
    shift_id        INTEGER NOT NULL REFERENCES shifts (id) ON DELETE RESTRICT,
    waiter_id       INTEGER NOT NULL REFERENCES users (id),
    table_id        INTEGER NOT NULL REFERENCES tables (id),
    guests_count    INTEGER NOT NULL CHECK (guests_count >= 1),
    status          TEXT    NOT NULL DEFAULT 'accepted'
                    CHECK (status IN ('accepted', 'cooking', 'ready', 'paid')),
    created_at      TEXT    NOT NULL,
    updated_at      TEXT    NOT NULL,
    paid_at         TEXT,
    -- официант заказа должен входить в состав смены заказа
    FOREIGN KEY (shift_id, waiter_id) REFERENCES shift_staff (shift_id, user_id) ON DELETE RESTRICT,
    CHECK ((status = 'paid' AND paid_at IS NOT NULL) OR (status <> 'paid' AND paid_at IS NULL))
);
CREATE INDEX IF NOT EXISTS ix_orders_shift_status ON orders (shift_id, status);
CREATE INDEX IF NOT EXISTS ix_orders_waiter_status ON orders (waiter_id, status);

CREATE TABLE IF NOT EXISTS order_items (
    id              INTEGER PRIMARY KEY,
    order_id        INTEGER NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    menu_item_id    INTEGER NOT NULL REFERENCES menu_items (id),
    quantity        INTEGER NOT NULL CHECK (quantity >= 1),
    unit_price_kop  INTEGER NOT NULL CHECK (unit_price_kop >= 0),
    UNIQUE (order_id, menu_item_id)
);

CREATE TABLE IF NOT EXISTS cash_receipts (
    id              INTEGER PRIMARY KEY,
    number          INTEGER NOT NULL UNIQUE CHECK (number > 0),
    order_id        INTEGER NOT NULL UNIQUE REFERENCES orders (id),
    amount_kop      INTEGER NOT NULL CHECK (amount_kop > 0),
    payment_method  TEXT    NOT NULL CHECK (payment_method IN ('cash', 'card')),
    waiter_id       INTEGER NOT NULL REFERENCES users (id),
    created_at      TEXT    NOT NULL
);
"""


# ---------------------------------------------------------------- преобразование дат

def dt_to_db(value: datetime | None) -> str | None:
    return value.isoformat(sep=" ", timespec="seconds") if value else None


def dt_from_db(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def date_to_db(value: date | None) -> str | None:
    return value.isoformat() if value else None


def date_from_db(value: str) -> date:
    return date.fromisoformat(value)


# ---------------------------------------------------------------- соединение

class Database:
    """Одно соединение на всё приложение (локальная однопользовательская программа).

    Чтение — через read(), изменения — через transaction(): BEGIN IMMEDIATE … COMMIT,
    при исключении — ROLLBACK, так что изменения внутри одной транзакции записываются целиком или никак.
    """

    def __init__(self, path: str) -> None:
        self.path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None: транзакциями управляем явно
        self._conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._in_transaction = False

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        yield self._conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        if self._in_transaction:  # вложенный вызов работает в рамках внешней транзакции
            yield self._conn
            return
        self._conn.execute("BEGIN IMMEDIATE")
        self._in_transaction = True
        try:
            yield self._conn
        except BaseException:
            if self._conn.in_transaction:
                self._conn.execute("ROLLBACK")
            raise
        else:
            self._conn.execute("COMMIT")
        finally:
            self._in_transaction = False

    def create_schema(self) -> None:
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        self._conn.close()
