"""Общие виджеты tkinter: модальное окно, таблица, поле даты, оформление."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any

from cafe.models import OrderStatus

STATUS_COLORS = {
    OrderStatus.ACCEPTED: "#1565c0",
    OrderStatus.COOKING: "#ef6c00",
    OrderStatus.READY: "#2e7d32",
    OrderStatus.PAID: "#757575",
}
MUTED = "#9e9e9e"
WARNING = "#c62828"
OK = "#2e7d32"
HINT = "#757575"


def setup_style(root: tk.Tk) -> None:
    style = ttk.Style(root)
    if "vista" in style.theme_names():
        style.theme_use("vista")
    elif "clam" in style.theme_names():
        style.theme_use("clam")
    default = tkfont.nametofont("TkDefaultFont")
    bold = default.copy()
    bold.configure(weight="bold")
    root._bold_font = bold  # noqa: SLF001 — держим ссылку, чтобы шрифт не удалился
    title = default.copy()
    title.configure(size=default.cget("size") + 4, weight="bold")
    root._title_font = title  # noqa: SLF001
    style.configure("Title.TLabel", font=title)
    style.configure("Bold.TLabel", font=bold)
    style.configure("Hint.TLabel", foreground=HINT)
    style.configure("Error.TLabel", foreground=WARNING)
    style.configure("Ok.TLabel", foreground=OK)
    style.configure("Treeview", rowheight=int(default.metrics("linespace") * 1.5))


def bold_font(widget: tk.Misc) -> tkfont.Font:
    return widget._root()._bold_font  # noqa: SLF001


def title_font(widget: tk.Misc) -> tkfont.Font:
    return widget._root()._title_font  # noqa: SLF001


def center(window: tk.Toplevel | tk.Tk, width: int, height: int) -> None:
    window.update_idletasks()
    x = max((window.winfo_screenwidth() - width) // 2, 0)
    y = max((window.winfo_screenheight() - height) // 3, 0)
    window.geometry(f"{width}x{height}+{x}+{y}")


def scaled(widget: tk.Misc, pixels: int) -> int:
    """Размер в пикселях с учётом масштаба экрана (96 dpi = 1.0)."""
    return int(pixels * widget.winfo_fpixels("1i") / 96)


# ---------------------------------------------------------------- модальное окно

class Dialog(tk.Toplevel):
    """Окно-диалог. show() делает его модальным и ждёт закрытия; возвращает True, если принято."""

    def __init__(self, parent: tk.Misc, title: str, size: tuple[int, int] | None = None) -> None:
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.accepted = False
        self._size = size
        master = parent.winfo_toplevel()
        if master.winfo_viewable():
            self.transient(master)
        self.protocol("WM_DELETE_WINDOW", self.reject)
        self.bind("<Escape>", lambda _e: self.reject())

    def accept(self) -> None:
        self.accepted = True
        self.destroy()

    def reject(self) -> None:
        self.accepted = False
        self.destroy()

    def show(self) -> bool:
        if self._size:
            center(self, scaled(self, self._size[0]), scaled(self, self._size[1]))
        self.deiconify()
        self.lift()
        previous = self.grab_current()
        self.grab_set()
        self.focus_set()
        self.wait_window()
        if previous is not None and previous.winfo_exists():
            previous.grab_set()  # вернуть модальность родительскому диалогу
        return self.accepted


def button_row(parent: tk.Misc, buttons: Sequence[tuple[str, Callable[[], None]]], *, side: str = "right") -> ttk.Frame:
    frame = ttk.Frame(parent)
    items = list(buttons) if side == "left" else list(reversed(buttons))
    for text, command in items:
        ttk.Button(frame, text=text, command=command).pack(side=side, padx=3)
    return frame


# ---------------------------------------------------------------- таблица

@dataclass
class Row:
    id: Any
    values: Sequence[object]
    color: str | None = None
    bold: bool = False


class Table(ttk.Frame):
    """Список на основе ttk.Treeview с прокруткой; хранит id строк и сохраняет выделение."""

    def __init__(
        self,
        parent: tk.Misc,
        columns: Sequence[tuple[str, int]] | Sequence[tuple[str, int, str]],
        *,
        stretch: int | None = None,
        height: int = 10,
    ) -> None:
        super().__init__(parent)
        self._ids: dict[str, Any] = {}
        ids = [f"c{i}" for i in range(len(columns))]
        self.tree = ttk.Treeview(self, columns=ids, show="headings", selectmode="browse", height=height)
        for i, col in enumerate(columns):
            title, width = col[0], col[1]
            anchor = col[2] if len(col) > 2 else "w"
            self.tree.heading(ids[i], text=title, anchor=anchor)
            self.tree.column(ids[i], width=scaled(self, width), minwidth=scaled(self, 30), anchor=anchor,
                             stretch=(i == stretch))
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.tree.tag_configure("bold", font=bold_font(self))
        self._color_tags: set[str] = set()

    def set_headings(self, titles: Sequence[str]) -> None:
        for i, title in enumerate(titles):
            self.tree.heading(f"c{i}", text=title)

    def _color_tag(self, color: str) -> str:
        tag = f"fg{color}"
        if tag not in self._color_tags:
            self.tree.tag_configure(tag, foreground=color)
            self._color_tags.add(tag)
        return tag

    def fill(self, rows: Sequence[Row]) -> None:
        selected = self.selected_id()
        self.tree.delete(*self.tree.get_children())
        self._ids.clear()
        reselect = None
        for index, row in enumerate(rows):
            tags = []
            if row.color:
                tags.append(self._color_tag(row.color))
            if row.bold:
                tags.append("bold")
            iid = f"r{index}"
            self.tree.insert("", "end", iid=iid, values=["" if v is None else str(v) for v in row.values],
                             tags=tags)
            self._ids[iid] = row.id
            if row.id == selected:
                reselect = iid
        if reselect:
            self.tree.selection_set(reselect)
            self.tree.see(reselect)

    def selected_id(self) -> Any:
        selection = self.tree.selection()
        return self._ids.get(selection[0]) if selection else None

    def select_index(self, index: int) -> None:
        children = self.tree.get_children()
        if 0 <= index < len(children):
            self.tree.selection_set(children[index])
            self.tree.see(children[index])

    def row_count(self) -> int:
        return len(self.tree.get_children())

    def row_values(self, index: int) -> list[str]:
        return list(self.tree.item(self.tree.get_children()[index], "values"))

    def on_activate(self, callback: Callable[[], None]) -> None:
        """Двойной щелчок или Enter по строке."""
        self.tree.bind("<Double-1>", lambda e: callback() if self.tree.identify_row(e.y) else None)
        self.tree.bind("<Return>", lambda _e: callback())

    def on_select(self, callback: Callable[[], None]) -> None:
        self.tree.bind("<<TreeviewSelect>>", lambda _e: callback())


# ---------------------------------------------------------------- поля ввода

class DateEntry(ttk.Frame):
    """Поле даты в формате ДД.ММ.ГГГГ; пустое значение допустимо."""

    FORMAT = "%d.%m.%Y"

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.var = tk.StringVar()
        self.entry = ttk.Entry(self, textvariable=self.var, width=12)
        self.entry.pack(side="left")
        ttk.Label(self, text="ДД.ММ.ГГГГ", style="Hint.TLabel").pack(side="left", padx=6)

    def value(self) -> date | None:
        """Дата или None для пустого поля. ValueError — если формат неверный."""
        text = self.var.get().strip()
        if not text:
            return None
        return datetime.strptime(text, self.FORMAT).date()

    def set_value(self, value: date | None) -> None:
        self.var.set(value.strftime(self.FORMAT) if value else "")

    def set_enabled(self, enabled: bool) -> None:
        self.entry.configure(state="normal" if enabled else "disabled")


def readonly_combo(parent: tk.Misc, values: Sequence[str], width: int = 30) -> ttk.Combobox:
    combo = ttk.Combobox(parent, values=list(values), state="readonly", width=width)
    if values:
        combo.current(0)
    return combo


class ReadOnlyText(tk.Text):
    """Многострочный текст только для чтения (подробности смены и т. п.)."""

    def __init__(self, parent: tk.Misc, **kwargs) -> None:
        super().__init__(parent, wrap="word", relief="flat", borderwidth=4, **kwargs)
        self.configure(state="disabled", background=parent.winfo_toplevel().cget("background"))
        self.tag_configure("bold", font=bold_font(self))
        self.tag_configure("title", font=title_font(self))
        self.tag_configure("warning", foreground=WARNING)

    def set_parts(self, parts: Sequence[tuple[str, str | None]]) -> None:
        self.configure(state="normal")
        self.delete("1.0", "end")
        for text, tag in parts:
            self.insert("end", text, tag or ())
        self.configure(state="disabled")
