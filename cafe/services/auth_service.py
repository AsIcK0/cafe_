"""Вход в систему и работа с паролями."""
from __future__ import annotations

import logging

import bcrypt

from cafe.db import SessionFactory
from cafe.models import EmployeeStatus, User
from cafe.repositories import UserRepository
from cafe.services.errors import AuthenticationError

log = logging.getLogger(__name__)

BCRYPT_ROUNDS = 12
MAX_PASSWORD_BYTES = 72  # ограничение bcrypt


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


class AuthService:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._sf = session_factory

    def needs_first_admin(self) -> bool:
        """True, если в БД ещё нет ни одного сотрудника."""
        with self._sf() as session:
            return UserRepository(session).count() == 0

    def login(self, login: str, password: str) -> User:
        login = (login or "").strip()
        if not login or not password:
            raise AuthenticationError("Введите логин и пароль.")
        with self._sf() as session:
            user = UserRepository(session).get_by_login(login)
            if user is None or not verify_password(password, user.password_hash):
                log.info("Неудачная попытка входа: %s", login)
                raise AuthenticationError("Неверный логин или пароль.")
            if user.status == EmployeeStatus.FIRED:
                log.info("Попытка входа уволенного сотрудника: %s", login)
                raise AuthenticationError("Вход запрещён: сотрудник уволен.")
            log.info("Вход: %s (%s)", user.login, user.role)
            return user
