"""Перетаскивание файлов из проводника в окно tkinter без сторонних библиотек.

В tkinter нет встроенного приёма файлов, поэтому:
* Windows — окну виджета разрешается приём файлов (DragAcceptFiles), а его оконная процедура
  перехватывает сообщение WM_DROPFILES (через ctypes);
* Linux и другие системы — используется Tk-пакет tkdnd, если он установлен в системе
  (например, пакет `tkdnd` в Debian/Ubuntu); иначе перетаскивание недоступно и остаётся кнопка «Добавить».
"""
from __future__ import annotations

import logging
import sys
import tkinter as tk
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

DropCallback = Callable[[list[Path]], None]

# ссылки на оконные процедуры: их нельзя отдавать сборщику мусора, пока окно существует
_keep_alive: list[object] = []


def enable_file_drop(widget: tk.Misc, callback: DropCallback) -> bool:
    """Разрешает бросать файлы на виджет (и его дочерние виджеты). Возвращает, доступно ли это."""
    if sys.platform == "win32":
        if widget.winfo_ismapped():
            _register_windows_tree(widget, callback)
        else:
            def on_map(_event: tk.Event) -> None:
                widget.unbind("<Map>", bind_id)
                _register_windows_tree(widget, callback)
            bind_id = widget.bind("<Map>", on_map, add="+")
        return True
    return _register_tkdnd(widget, callback)


# ---------------------------------------------------------------- Windows

def _register_windows_tree(widget: tk.Misc, callback: DropCallback) -> None:
    _register_windows(widget, callback)
    for child in widget.winfo_children():
        _register_windows_tree(child, callback)


def _register_windows(widget: tk.Misc, callback: DropCallback) -> None:
    import ctypes
    from ctypes import wintypes

    WM_DROPFILES = 0x0233
    GWLP_WNDPROC = -4
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32")
    user32.SetWindowLongPtrW.restype = ctypes.c_void_p
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    user32.CallWindowProcW.restype = LRESULT
    user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                       wintypes.LPARAM]
    shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
    shell32.DragQueryFileW.restype = wintypes.UINT
    shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
    shell32.DragFinish.argtypes = [ctypes.c_void_p]

    hwnd = widget.winfo_id()
    previous = {"proc": None}

    def window_proc(h, message, wparam, lparam):  # noqa: ANN001 — сигнатура задана WinAPI
        if message == WM_DROPFILES:
            try:
                count = shell32.DragQueryFileW(wparam, 0xFFFFFFFF, None, 0)
                paths = []
                for index in range(count):
                    length = shell32.DragQueryFileW(wparam, index, None, 0)
                    buffer = ctypes.create_unicode_buffer(length + 1)
                    shell32.DragQueryFileW(wparam, index, buffer, length + 1)
                    paths.append(Path(buffer.value))
                shell32.DragFinish(wparam)
                widget.after(0, callback, paths)  # обработку выполняем уже в цикле событий Tk
            except Exception:  # noqa: BLE001 — исключение из оконной процедуры уронило бы процесс
                log.exception("Ошибка при приёме перетаскиваемых файлов")
            return 0
        return user32.CallWindowProcW(previous["proc"], h, message, wparam, lparam)

    procedure = WNDPROC(window_proc)
    previous["proc"] = user32.SetWindowLongPtrW(hwnd, GWLP_WNDPROC, ctypes.cast(procedure, ctypes.c_void_p))
    shell32.DragAcceptFiles(hwnd, True)
    _keep_alive.append(procedure)


# ---------------------------------------------------------------- tkdnd (Linux и др.)

def _register_tkdnd(widget: tk.Misc, callback: DropCallback) -> bool:
    try:
        widget.tk.call("package", "require", "tkdnd")
    except tk.TclError:
        log.info("Пакет Tk tkdnd не найден — перетаскивание файлов недоступно, работает кнопка «Добавить».")
        return False

    def on_drop(data: str) -> str:
        callback([Path(p) for p in widget.tk.splitlist(data)])
        return "copy"

    command = widget.register(on_drop)
    widget.tk.call("tkdnd::drop_target", "register", widget._w, "DND_Files")  # noqa: SLF001
    widget.tk.call("bind", widget._w, "<<Drop:DND_Files>>", f"{command} %D")  # noqa: SLF001
    return True
