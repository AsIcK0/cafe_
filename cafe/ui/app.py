"""Точка входа интерфейса: запуск, вход, переключение экранов ролей."""
from __future__ import annotations

import logging
import sys
import tkinter as tk
from tkinter import messagebox

from cafe import APP_NAME
from cafe.bootstrap import AppContext, build_context
from cafe.config import load_settings
from cafe.logging_setup import setup_logging
from cafe.models import Role, User
from cafe.ui.admin.main_window import AdminFrame
from cafe.ui.common.messages import UNEXPECTED_ERROR_TEXT
from cafe.ui.common.widgets import center, scaled, setup_style
from cafe.ui.cook.main_window import CookFrame
from cafe.ui.first_admin_wizard import FirstAdminDialog
from cafe.ui.login_window import LoginFrame
from cafe.ui.role_window import RoleFrame
from cafe.ui.waiter.main_window import WaiterFrame

log = logging.getLogger(__name__)

ROLE_FRAMES: dict[Role, type[RoleFrame]] = {
    Role.ADMIN: AdminFrame,
    Role.WAITER: WaiterFrame,
    Role.COOK: CookFrame,
}


class AppController:
    """Управляет сменой экранов в главном окне: вход → экран роли → выход → вход."""

    def __init__(self, root: tk.Tk, ctx: AppContext) -> None:
        self.root = root
        self.ctx = ctx
        self.current: tk.Widget | None = None

    def start(self) -> bool:
        """Возвращает False, если пользователь отказался создавать первого администратора."""
        if self.ctx.auth.needs_first_admin():
            if not FirstAdminDialog(self.root, self.ctx).show():
                return False
        self.show_login()
        self.root.deiconify()
        return True

    def _set_screen(self, widget: tk.Widget, title: str, size: tuple[int, int]) -> None:
        if self.current is not None:
            self.current.destroy()
        self.current = widget
        widget.pack(fill="both", expand=True)
        self.root.title(f"{APP_NAME} — {title}")
        center(self.root, scaled(self.root, size[0]), scaled(self.root, size[1]))

    def show_login(self) -> None:
        self._set_screen(LoginFrame(self.root, self.ctx, self.on_logged_in), "вход", (380, 260))
        self.root.resizable(False, False)

    def on_logged_in(self, user: User) -> None:
        frame_cls = ROLE_FRAMES[user.role]
        self.root.resizable(True, True)
        self._set_screen(frame_cls(self.root, self.ctx, user, self.on_logout), user.role.label, (1240, 740))

    def on_logout(self) -> None:
        if isinstance(self.current, RoleFrame):
            log.info("Выход: %s", self.current.user.login)
        self.show_login()


def _enable_dpi_awareness() -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def _report_callback_exception(exc_type, exc, tb) -> None:  # noqa: ANN001
    log.critical("Необработанное исключение", exc_info=(exc_type, exc, tb))
    messagebox.showerror("Ошибка", UNEXPECTED_ERROR_TEXT)


def create_root() -> tk.Tk:
    _enable_dpi_awareness()
    root = tk.Tk()
    root.withdraw()
    root.title(APP_NAME)
    root.report_callback_exception = _report_callback_exception
    setup_style(root)
    return root


def run() -> int:
    settings = load_settings()
    log_path = setup_logging(settings.log_dir)
    log.info("Запуск приложения")
    root = create_root()
    try:
        ctx = build_context(settings)
    except Exception:
        log.exception("Не удалось открыть базу данных")
        messagebox.showerror("Ошибка запуска", f"Не удалось открыть базу данных.\nПодробности в журнале: {log_path}")
        root.destroy()
        return 1

    controller = AppController(root, ctx)
    try:
        if not controller.start():
            root.destroy()
            return 0
        log.info("Приложение готово к работе")
        root.mainloop()
        return 0
    finally:
        ctx.close()
        log.info("Завершение работы")
