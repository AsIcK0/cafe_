"""Сохранение отчётов и ПКО: выбор пути в диалоге проводника."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog

from cafe.models import Order
from cafe.reports.data import ReportData
from cafe.reports.export import export_receipt, export_report
from cafe.reports.receipt_pdf import receipt_filename
from cafe.ui.common.messages import run_safely, show_info

_TYPES = {"pdf": ("Документ PDF", "*.pdf"), "xlsx": ("Книга Excel", "*.xlsx")}
_last_dir: str | None = None


def _default_dir() -> str:
    if _last_dir:
        return _last_dir
    documents = Path.home() / "Documents"
    return str(documents if documents.is_dir() else Path.home())


def ask_save_path(parent: tk.Misc, default_name: str, fmt: str) -> Path | None:
    global _last_dir
    path = filedialog.asksaveasfilename(
        parent=parent.winfo_toplevel(), title="Сохранить файл", initialdir=_default_dir(),
        initialfile=default_name, defaultextension=f".{fmt}", filetypes=[_TYPES[fmt]],
    )
    if not path:
        return None
    result = Path(path)
    if result.suffix.lower() != f".{fmt}":
        result = result.with_name(result.name + f".{fmt}")
    _last_dir = str(result.parent)
    return result


def save_report(parent: tk.Misc, report: ReportData, fmt: str) -> Path | None:
    path = ask_save_path(parent, report.default_filename(fmt), fmt)
    if path is None:
        return None
    saved = run_safely(parent, export_report, report, path)
    if saved is not None:
        show_info(parent, f"Отчёт сохранён:\n{saved}")
    return saved


def save_receipt(parent: tk.Misc, order: Order) -> Path | None:
    path = ask_save_path(parent, receipt_filename(order), "pdf")
    if path is None:
        return None
    saved = run_safely(parent, export_receipt, order, path)
    if saved is not None:
        show_info(parent, f"ПКО сохранён:\n{saved}")
    return saved
