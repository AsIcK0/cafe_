"""Базовый экран роли: шапка с именем пользователя и кнопкой «Выйти»."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from cafe.bootstrap import AppContext
from cafe.models import User


class RoleFrame(ttk.Frame):
    title = ""

    def __init__(self, parent: tk.Misc, ctx: AppContext, user: User, on_logout: Callable[[], None]) -> None:
        super().__init__(parent, padding=8)
        self.ctx = ctx
        self.user = user
        self._on_logout = on_logout
        self.child_windows: list[tk.Toplevel] = []

        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 6))
        ttk.Label(header, text=user.full_name, style="Bold.TLabel").pack(side="left")
        ttk.Label(header, text=f" · {user.role.label}").pack(side="left")
        self.logout_button = ttk.Button(header, text="Выйти", command=self.logout)
        self.logout_button.pack(side="right")
        self.content = ttk.Frame(self)
        self.content.pack(fill="both", expand=True)

    def logout(self) -> None:
        self._on_logout()

    def destroy(self) -> None:
        for window in self.child_windows:
            if window.winfo_exists():
                window.destroy()
        super().destroy()
