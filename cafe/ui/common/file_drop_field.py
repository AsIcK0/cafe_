"""Поле для файла: кнопка «Добавить» и перетаскивание файла из проводника (drag-and-drop)."""
from __future__ import annotations

import math
import os
import subprocess
import sys
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, ttk

from cafe.services.file_storage import IMAGE_EXTENSIONS, FileKind, allowed_extensions, check_file, kind_label
from cafe.ui.common import messages
from cafe.ui.common.dnd import enable_file_drop

_NORMAL_BORDER = "#9e9e9e"
_ERROR_BORDER = "#c62828"
_FORMATS = {FileKind.PHOTO: "JPG, PNG", FileKind.CONTRACT: "PDF, JPG, PNG"}


def open_with_system(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])  # noqa: S603, S607
    else:
        subprocess.Popen(["xdg-open", str(path)])  # noqa: S603, S607


class FileDropField(ttk.Frame):
    PREVIEW = 160

    def __init__(self, parent: tk.Misc, kind: FileKind, on_change: Callable[[], None] | None = None) -> None:
        super().__init__(parent)
        self.kind = kind
        self._on_change = on_change
        self._new_file: Path | None = None
        self._existing: Path | None = None
        self._image: tk.PhotoImage | None = None

        height = self.PREVIEW if kind == FileKind.PHOTO else self.PREVIEW // 2
        self.box = tk.Frame(self, highlightthickness=2, highlightbackground=_NORMAL_BORDER,
                            highlightcolor=_NORMAL_BORDER, background="#fafafa",
                            width=self.PREVIEW + 40, height=height)
        self.box.pack_propagate(False)
        self.preview = tk.Label(self.box, background="#fafafa", foreground="#616161", justify="center",
                                wraplength=self.PREVIEW)
        self.preview.pack(expand=True, fill="both")
        self.name_label = ttk.Label(self, style="Hint.TLabel", wraplength=self.PREVIEW + 40, justify="center")
        buttons = ttk.Frame(self)
        self.add_button = ttk.Button(buttons, text="Добавить", command=self.choose_file)
        self.open_button = ttk.Button(buttons, text="Открыть", command=self._open)
        self.add_button.pack(side="left", padx=2)
        self.open_button.pack(side="left", padx=2)

        self.box.pack()
        self.name_label.pack(pady=(2, 0))
        buttons.pack(pady=3)
        self.drop_enabled = enable_file_drop(self.box, self.handle_drop)
        self._read_only = False
        self._refresh()

    # ---------------------------------------------------------------- API

    def new_file(self) -> Path | None:
        """Файл, выбранный в этой форме (None — не менялся)."""
        return self._new_file

    def current_file(self) -> Path | None:
        return self._new_file or self._existing

    def set_existing(self, path: Path | None) -> None:
        self._existing = path
        self._new_file = None
        self._refresh()

    def set_file(self, path: Path) -> bool:
        error = check_file(path, self.kind)
        if error:
            messages.show_error(self, error)
            return False
        self._new_file = path
        self.set_error(False)
        self._refresh()
        if self._on_change:
            self._on_change()
        return True

    def choose_file(self) -> None:
        patterns = " ".join(f"*{e} *{e.upper()}" for e in allowed_extensions(self.kind))
        path = filedialog.askopenfilename(
            parent=self, title=f"{kind_label(self.kind)}: выбор файла",
            filetypes=[(f"{kind_label(self.kind)} ({_FORMATS[self.kind]})", patterns)],
        )
        if path:
            self.set_file(Path(path))

    def handle_drop(self, paths: list[Path]) -> None:
        """Обработка брошенных на поле файлов (берётся первый)."""
        if self._read_only or not paths:
            return
        path = paths[0]
        if path.suffix.lower() not in allowed_extensions(self.kind):
            messages.show_error(self, f"{kind_label(self.kind)}: недопустимый формат. Допустимо: {_FORMATS[self.kind]}.")
            return
        self.set_file(path)

    def set_error(self, error: bool) -> None:
        color = _ERROR_BORDER if error else _NORMAL_BORDER
        self.box.configure(highlightbackground=color, highlightcolor=color)

    def has_error(self) -> bool:
        return self.box.cget("highlightbackground") == _ERROR_BORDER

    def set_read_only(self, read_only: bool) -> None:
        self._read_only = read_only
        self.add_button.configure(state="disabled" if read_only else "normal")

    # ---------------------------------------------------------------- внутреннее

    def _refresh(self) -> None:
        current = self.current_file()
        exists = current is not None and current.exists()
        self.open_button.configure(state="normal" if exists else "disabled")
        self._image = None
        if current is None:
            hint = "Перетащите файл сюда\nили нажмите «Добавить»" if self.drop_enabled else "Нажмите «Добавить»"
            self.preview.configure(image="", text=hint)
            self.name_label.configure(text="")
            return
        self.name_label.configure(text=current.name if self._new_file else "Файл сохранён в карточке")
        suffix = current.suffix.lower()
        if suffix == ".png":
            try:
                image = tk.PhotoImage(file=str(current))
                factor = max(1, math.ceil(max(image.width(), image.height()) / self.PREVIEW))
                self._image = image.subsample(factor) if factor > 1 else image
                self.preview.configure(image=self._image, text="")
                return
            except tk.TclError:
                pass
        if suffix in IMAGE_EXTENSIONS:
            # tkinter не умеет показывать JPEG без сторонних библиотек
            self.preview.configure(image="", text=f"Изображение {suffix[1:].upper()}\n(откройте кнопкой «Открыть»)")
        else:
            self.preview.configure(image="", text="PDF-документ")

    def _open(self) -> None:
        current = self.current_file()
        if current and current.exists():
            messages.run_safely(self, open_with_system, current)
