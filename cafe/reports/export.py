"""Сохранение отчётов и ПКО в файл с понятными сообщениями об ошибках."""
from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from cafe.models import Order
from cafe.reports.data import ReportData
from cafe.reports.pdf_report import write_pdf
from cafe.reports.receipt_pdf import write_receipt_pdf
from cafe.reports.xlsx_report import write_xlsx
from cafe.services.errors import ServiceError

log = logging.getLogger(__name__)


def _save(path: Path, writer: Callable[[Path], None]) -> Path:
    try:
        writer(path)
    except ServiceError:
        raise
    except PermissionError as exc:
        log.warning("Нет доступа к файлу %s: %s", path, exc)
        raise ServiceError(
            f"Не удалось сохранить файл «{path.name}»: нет доступа. "
            "Возможно, он открыт в другой программе — закройте его и повторите."
        ) from exc
    except OSError as exc:
        log.exception("Ошибка записи файла %s", path)
        raise ServiceError(f"Не удалось сохранить файл «{path.name}»: {exc.strerror or exc}.") from exc
    log.info("Сохранён файл %s", path)
    return path


def export_report(report: ReportData, path: Path) -> Path:
    """Формат определяется расширением: .pdf или .xlsx."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _save(path, lambda p: write_pdf(report, p))
    if suffix == ".xlsx":
        return _save(path, lambda p: write_xlsx(report, p))
    raise ServiceError("Поддерживаются только форматы PDF и XLSX.")


def export_receipt(order: Order, path: Path) -> Path:
    if path.suffix.lower() != ".pdf":
        path = path.with_suffix(".pdf")
    return _save(path, lambda p: write_receipt_pdf(order, p))
