"""Точка входа интерфейса: запуск, вход, переключение окон ролей."""
from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QLibraryInfo, QLocale, QObject, QTranslator
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from cafe import APP_NAME
from cafe.bootstrap import AppContext, build_context
from cafe.config import load_settings
from cafe.logging_setup import setup_logging
from cafe.models import Role, User
from cafe.ui.admin.main_window import AdminMainWindow
from cafe.ui.common.messages import UNEXPECTED_ERROR_TEXT
from cafe.ui.cook.main_window import CookMainWindow
from cafe.ui.first_admin_wizard import FirstAdminDialog
from cafe.ui.login_window import LoginWindow
from cafe.ui.role_window import RoleWindow
from cafe.ui.waiter.main_window import WaiterMainWindow

log = logging.getLogger(__name__)

APP_STYLE = """
QLineEdit[error="true"], QComboBox[error="true"], QDateEdit[error="true"],
QSpinBox[error="true"], QTableWidget[error="true"] {
    border: 1px solid #c62828; background: #ffebee;
}
"""

ROLE_WINDOWS: dict[Role, type[RoleWindow]] = {
    Role.ADMIN: AdminMainWindow,
    Role.WAITER: WaiterMainWindow,
    Role.COOK: CookMainWindow,
}


class AppController(QObject):
    """Управляет сменой окон: вход → окно роли → выход → вход."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.login_window: LoginWindow | None = None
        self.role_window: RoleWindow | None = None

    def start(self) -> bool:
        """Возвращает False, если пользователь отказался создавать первого администратора."""
        if self.ctx.auth.needs_first_admin():
            dialog = FirstAdminDialog(self.ctx)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
        self.show_login()
        return True

    def show_login(self) -> None:
        self.login_window = LoginWindow(self.ctx)
        self.login_window.loggedIn.connect(self.on_logged_in)
        self.login_window.show()

    def on_logged_in(self, user: User) -> None:
        window_cls = ROLE_WINDOWS[user.role]
        self.role_window = window_cls(self.ctx, user)
        self.role_window.logoutRequested.connect(self.on_logout)
        self.role_window.show()
        if self.login_window is not None:
            self.login_window.close()
            self.login_window.deleteLater()
            self.login_window = None

    def on_logout(self) -> None:
        if self.role_window is not None:
            log.info("Выход: %s", self.role_window.user.login)
        self.show_login()  # сначала показываем вход, чтобы приложение не закрылось
        if self.role_window is not None:
            self.role_window.close()
            self.role_window.deleteLater()
            self.role_window = None


def _install_translations(app: QApplication) -> None:
    """Русская локаль и перевод стандартных диалогов Qt. Ошибка здесь не должна мешать запуску."""
    try:
        russian = QLocale(QLocale.Language.Russian, QLocale.Country.Russia)
        QLocale.setDefault(russian)
        translator = QTranslator(app)
        path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if translator.load(russian, "qtbase", "_", path):
            app.installTranslator(translator)
        else:
            log.warning("Перевод Qt (qtbase_ru) не найден в %s", path)
    except Exception:  # noqa: BLE001
        log.exception("Не удалось подключить русский перевод Qt")


def create_application(argv: list[str]) -> QApplication:
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLE)
    _install_translations(app)
    return app


def _install_excepthook() -> None:
    def hook(exc_type, exc, tb) -> None:
        log.critical("Необработанное исключение", exc_info=(exc_type, exc, tb))
        if QApplication.instance() is not None:
            QMessageBox.critical(None, "Ошибка", UNEXPECTED_ERROR_TEXT)

    sys.excepthook = hook


def run() -> int:
    settings = load_settings()
    log_path = setup_logging(settings.log_dir)
    log.info("Запуск приложения")
    _install_excepthook()
    app = create_application(sys.argv)

    try:
        ctx = build_context(settings)
    except Exception:
        log.exception("Не удалось открыть базу данных")
        QMessageBox.critical(
            None, "Ошибка запуска",
            f"Не удалось открыть базу данных.\nПодробности в журнале: {log_path}",
        )
        return 1

    controller = AppController(ctx)
    try:
        if not controller.start():
            return 0
        log.info("Приложение готово к работе")
        return app.exec()
    finally:
        ctx.close()
        log.info("Завершение работы")
