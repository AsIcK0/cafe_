"""Экран входа по логину и паролю."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.models import User
from cafe.services.errors import ServiceError
from cafe.ui.common import messages


class LoginFrame(ttk.Frame):
    def __init__(self, parent: tk.Misc, ctx: AppContext, on_login: Callable[[User], None]) -> None:
        super().__init__(parent, padding=(32, 20))
        self._ctx = ctx
        self._on_login = on_login

        ttk.Label(self, text="Кафе", style="Title.TLabel").grid(row=0, column=0, columnspan=2)
        ttk.Label(self, text="Вход в систему").grid(row=1, column=0, columnspan=2, pady=(0, 12))
        ttk.Label(self, text="Логин").grid(row=2, column=0, sticky="w", padx=(0, 8))
        self.login_entry = ttk.Entry(self, width=28)
        self.login_entry.grid(row=2, column=1, pady=3)
        ttk.Label(self, text="Пароль").grid(row=3, column=0, sticky="w", padx=(0, 8))
        self.password_entry = ttk.Entry(self, width=28, show="•")
        self.password_entry.grid(row=3, column=1, pady=3)
        self.error_label = ttk.Label(self, style="Error.TLabel", wraplength=300)
        self.error_label.grid(row=4, column=0, columnspan=2, pady=(4, 4))
        self.login_button = ttk.Button(self, text="Войти", command=self.submit)
        self.login_button.grid(row=5, column=0, columnspan=2, sticky="ew")

        self.login_entry.bind("<Return>", lambda _e: self.password_entry.focus_set())
        self.password_entry.bind("<Return>", lambda _e: self.submit())
        self.after(50, self.login_entry.focus_set)

    def submit(self) -> None:
        self.error_label.configure(text="")
        try:
            user = self._ctx.auth.login(self.login_entry.get(), self.password_entry.get())
        except ServiceError as exc:
            self.error_label.configure(text=exc.message)
            self.password_entry.delete(0, "end")
            self.password_entry.focus_set()
            return
        except Exception as exc:  # noqa: BLE001
            messages.show_error(self, exc)
            return
        self._on_login(user)
