from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from .ui_theme import Palette


class Card(tk.Frame):
    def __init__(self, master, palette: Palette, **kwargs):
        super().__init__(master, bg=palette.surface, highlightthickness=1, highlightbackground=palette.border, bd=0, **kwargs)
        self.palette = palette


class MetricCard(Card):
    def __init__(self, master, palette: Palette, title: str, value: str = "—", detail: str = "", symbol: str = "•"):
        super().__init__(master, palette, padx=16, pady=14)
        top = tk.Frame(self, bg=palette.surface)
        top.pack(fill="x")
        tk.Label(top, text=symbol, bg=palette.accent_soft, fg=palette.accent, font=("Segoe UI Semibold", 13), width=3, height=1).pack(side="left")
        tk.Label(top, text=title, bg=palette.surface, fg=palette.muted, font=("Segoe UI", 9)).pack(side="left", padx=(9, 0))
        self.value_var = tk.StringVar(value=value)
        self.detail_var = tk.StringVar(value=detail)
        tk.Label(self, textvariable=self.value_var, bg=palette.surface, fg=palette.text, font=("Segoe UI Semibold", 24)).pack(anchor="w", pady=(12, 0))
        tk.Label(self, textvariable=self.detail_var, bg=palette.surface, fg=palette.muted, font=("Segoe UI", 8), wraplength=240, justify="left").pack(anchor="w", pady=(2, 0))

    def set(self, value: object, detail: str = "") -> None:
        self.value_var.set(str(value))
        self.detail_var.set(detail)


class EmptyState(tk.Frame):
    def __init__(self, master, palette: Palette, title: str, detail: str, action: str | None = None, command: Callable | None = None):
        super().__init__(master, bg=palette.surface)
        tk.Label(self, text="✦", bg=palette.surface, fg=palette.accent, font=("Segoe UI Semibold", 30)).pack(pady=(24, 6))
        tk.Label(self, text=title, bg=palette.surface, fg=palette.text, font=("Segoe UI Semibold", 13)).pack()
        tk.Label(self, text=detail, bg=palette.surface, fg=palette.muted, font=("Segoe UI", 9), wraplength=420, justify="center").pack(padx=20, pady=(5, 12))
        if action and command:
            ttk.Button(self, text=action, style="Primary.TButton", command=command).pack(pady=(0, 20))


class ToastManager:
    def __init__(self, root: tk.Tk, palette: Palette):
        self.root = root
        self.palette = palette
        self.current: tk.Toplevel | None = None

    def show(self, title: str, message: str, kind: str = "info", duration: int = 3200) -> None:
        if self.current is not None:
            try:
                self.current.destroy()
            except tk.TclError:
                pass
        top = tk.Toplevel(self.root)
        self.current = top
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        color = {"success": self.palette.success, "warning": self.palette.warning, "error": self.palette.danger}.get(kind, self.palette.accent)
        frame = tk.Frame(top, bg=self.palette.surface, highlightthickness=1, highlightbackground=self.palette.border, padx=14, pady=11)
        frame.pack(fill="both", expand=True)
        tk.Frame(frame, bg=color, width=4).pack(side="left", fill="y", padx=(0, 11))
        body = tk.Frame(frame, bg=self.palette.surface)
        body.pack(side="left", fill="both", expand=True)
        tk.Label(body, text=title, bg=self.palette.surface, fg=self.palette.text, font=("Segoe UI Semibold", 10)).pack(anchor="w")
        tk.Label(body, text=message, bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI", 9), wraplength=330, justify="left").pack(anchor="w", pady=(2, 0))
        top.update_idletasks()
        x = self.root.winfo_rootx() + self.root.winfo_width() - top.winfo_reqwidth() - 22
        y = self.root.winfo_rooty() + 70
        top.geometry(f"+{max(0, x)}+{max(0, y)}")
        top.after(duration, lambda: self._close(top))

    def _close(self, top: tk.Toplevel) -> None:
        try:
            top.destroy()
        except tk.TclError:
            pass
        if self.current is top:
            self.current = None
