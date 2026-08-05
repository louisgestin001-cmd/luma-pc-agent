from __future__ import annotations

from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk


@dataclass(frozen=True, slots=True)
class Palette:
    bg: str
    sidebar: str
    surface: str
    surface_alt: str
    surface_hover: str
    border: str
    text: str
    muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    success: str
    warning: str
    danger: str
    user_bubble: str
    assistant_bubble: str


DARK = Palette(
    bg="#0B1020",
    sidebar="#0D1426",
    surface="#131C31",
    surface_alt="#18233B",
    surface_hover="#202D49",
    border="#2A3857",
    text="#F4F7FF",
    muted="#9EABC2",
    accent="#7C6CFF",
    accent_hover="#9185FF",
    accent_soft="#25224A",
    success="#40D39C",
    warning="#F6C85F",
    danger="#FF6B7A",
    user_bubble="#2A3470",
    assistant_bubble="#17233B",
)

LIGHT = Palette(
    bg="#F4F6FB",
    sidebar="#FFFFFF",
    surface="#FFFFFF",
    surface_alt="#EDF1F8",
    surface_hover="#E5EAF4",
    border="#D9E0EC",
    text="#15203A",
    muted="#63708A",
    accent="#6757E8",
    accent_hover="#5648CC",
    accent_soft="#ECE9FF",
    success="#18875E",
    warning="#9A6A00",
    danger="#C93D50",
    user_bubble="#E7E4FF",
    assistant_bubble="#F0F3F9",
)


def palette_for(theme: str) -> Palette:
    return LIGHT if str(theme).lower() == "light" else DARK


def apply_theme(root: tk.Misc, palette: Palette) -> ttk.Style:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    root.configure(bg=palette.bg)
    root.option_add("*Font", "{Segoe UI} 10")
    root.option_add("*TCombobox*Listbox.font", "{Segoe UI} 10")
    root.option_add("*TCombobox*Listbox.background", palette.surface)
    root.option_add("*TCombobox*Listbox.foreground", palette.text)
    root.option_add("*TCombobox*Listbox.selectBackground", palette.accent)
    root.option_add("*TCombobox*Listbox.selectForeground", "white")

    style.configure(".", background=palette.bg, foreground=palette.text, fieldbackground=palette.surface)
    style.configure("TFrame", background=palette.bg)
    style.configure("Surface.TFrame", background=palette.surface)
    style.configure("SurfaceAlt.TFrame", background=palette.surface_alt)
    style.configure("Sidebar.TFrame", background=palette.sidebar)
    style.configure("Card.TFrame", background=palette.surface, relief="flat")

    style.configure("TLabel", background=palette.bg, foreground=palette.text)
    style.configure("Surface.TLabel", background=palette.surface, foreground=palette.text)
    style.configure("SurfaceMuted.TLabel", background=palette.surface, foreground=palette.muted)
    style.configure("Sidebar.TLabel", background=palette.sidebar, foreground=palette.text)
    style.configure("SidebarMuted.TLabel", background=palette.sidebar, foreground=palette.muted)
    style.configure("Title.TLabel", background=palette.bg, foreground=palette.text, font=("Segoe UI Semibold", 24))
    style.configure("Subtitle.TLabel", background=palette.bg, foreground=palette.muted, font=("Segoe UI", 10))
    style.configure("CardTitle.TLabel", background=palette.surface, foreground=palette.text, font=("Segoe UI Semibold", 12))
    style.configure("Metric.TLabel", background=palette.surface, foreground=palette.text, font=("Segoe UI Semibold", 24))
    style.configure("MetricMuted.TLabel", background=palette.surface, foreground=palette.muted, font=("Segoe UI", 9))
    style.configure("Accent.TLabel", background=palette.bg, foreground=palette.accent, font=("Segoe UI Semibold", 10))
    style.configure("Success.TLabel", background=palette.bg, foreground=palette.success)
    style.configure("Warning.TLabel", background=palette.bg, foreground=palette.warning)
    style.configure("Danger.TLabel", background=palette.bg, foreground=palette.danger)

    style.configure(
        "TButton", background=palette.surface_alt, foreground=palette.text,
        borderwidth=0, focuscolor="", padding=(12, 8), font=("Segoe UI Semibold", 9),
    )
    style.map("TButton", background=[("active", palette.surface_hover), ("pressed", palette.border)], foreground=[("disabled", palette.muted)])
    style.configure("Primary.TButton", background=palette.accent, foreground="white", padding=(14, 9))
    style.map("Primary.TButton", background=[("active", palette.accent_hover), ("pressed", palette.accent_hover)], foreground=[("disabled", "#D6D1FF")])
    style.configure("Danger.TButton", background=palette.danger, foreground="white")
    style.map("Danger.TButton", background=[("active", palette.danger)])
    style.configure("Ghost.TButton", background=palette.surface, foreground=palette.text, padding=(10, 7))
    style.map("Ghost.TButton", background=[("active", palette.surface_hover)])
    style.configure("Sidebar.TButton", background=palette.sidebar, foreground=palette.muted, anchor="w", padding=(16, 11), font=("Segoe UI Semibold", 10))
    style.map("Sidebar.TButton", background=[("active", palette.surface_alt)], foreground=[("active", palette.text)])
    style.configure("SidebarActive.TButton", background=palette.accent_soft, foreground=palette.text, anchor="w", padding=(16, 11), font=("Segoe UI Semibold", 10))
    style.map("SidebarActive.TButton", background=[("active", palette.accent_soft)], foreground=[("active", palette.text)])

    style.configure("TEntry", fieldbackground=palette.surface_alt, foreground=palette.text, bordercolor=palette.border, lightcolor=palette.border, darkcolor=palette.border, insertcolor=palette.text, padding=8)
    style.map("TEntry", bordercolor=[("focus", palette.accent)])
    style.configure("TCombobox", fieldbackground=palette.surface_alt, background=palette.surface_alt, foreground=palette.text, arrowcolor=palette.text, bordercolor=palette.border, padding=7)
    style.map("TCombobox", fieldbackground=[("readonly", palette.surface_alt)], foreground=[("readonly", palette.text)], bordercolor=[("focus", palette.accent)])
    style.configure("TSpinbox", fieldbackground=palette.surface_alt, foreground=palette.text, arrowcolor=palette.text, bordercolor=palette.border, padding=7)
    style.configure("TCheckbutton", background=palette.bg, foreground=palette.text, focuscolor="")
    style.map("TCheckbutton", background=[("active", palette.bg)], foreground=[("disabled", palette.muted)])
    style.configure("Surface.TCheckbutton", background=palette.surface, foreground=palette.text)
    style.map("Surface.TCheckbutton", background=[("active", palette.surface)])

    style.configure("Treeview", background=palette.surface, fieldbackground=palette.surface, foreground=palette.text, rowheight=34, borderwidth=0, relief="flat")
    style.map("Treeview", background=[("selected", palette.accent_soft)], foreground=[("selected", palette.text)])
    style.configure("Treeview.Heading", background=palette.surface_alt, foreground=palette.muted, borderwidth=0, relief="flat", padding=(8, 8), font=("Segoe UI Semibold", 9))
    style.map("Treeview.Heading", background=[("active", palette.surface_hover)])
    style.configure("Vertical.TScrollbar", background=palette.surface_alt, troughcolor=palette.surface, bordercolor=palette.surface, arrowcolor=palette.muted)
    style.configure("Horizontal.TScrollbar", background=palette.surface_alt, troughcolor=palette.surface, bordercolor=palette.surface, arrowcolor=palette.muted)
    style.configure("TNotebook", background=palette.bg, borderwidth=0)
    style.configure("TNotebook.Tab", background=palette.surface, foreground=palette.muted, borderwidth=0, padding=(14, 8))
    style.map("TNotebook.Tab", background=[("selected", palette.accent_soft), ("active", palette.surface_hover)], foreground=[("selected", palette.text)])
    style.configure("TProgressbar", troughcolor=palette.surface_alt, background=palette.accent, borderwidth=0, thickness=8)
    style.configure("Horizontal.TSeparator", background=palette.border)
    return style


def configure_text(widget: tk.Text, palette: Palette, *, surface: bool = True, readonly: bool = False) -> None:
    widget.configure(
        bg=palette.surface if surface else palette.bg,
        fg=palette.text,
        insertbackground=palette.text,
        selectbackground=palette.accent,
        selectforeground="white",
        relief="flat",
        borderwidth=0,
        highlightthickness=1,
        highlightbackground=palette.border,
        highlightcolor=palette.accent,
    )
    if readonly:
        widget.configure(state="disabled")
