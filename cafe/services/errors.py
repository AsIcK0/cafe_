"""Ошибки бизнес-логики. Текст message показывается пользователю как есть."""
from __future__ import annotations


class ServiceError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ValidationError(ServiceError):
    """Неверные данные. field_errors: имя поля -> сообщение."""

    def __init__(self, message: str, field_errors: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.field_errors = field_errors or {}

    @classmethod
    def from_fields(cls, field_errors: dict[str, str]) -> ValidationError:
        lines = "\n".join(f"• {msg}" for msg in field_errors.values())
        return cls(f"Исправьте ошибки:\n{lines}", field_errors)


class PermissionDenied(ServiceError):
    pass


class AuthenticationError(ServiceError):
    pass


class NotFoundError(ServiceError):
    pass


class BusinessRuleError(ServiceError):
    """Действие нарушает правило предметной области (например, недопустимый переход статуса)."""
