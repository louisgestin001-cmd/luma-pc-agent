from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import LumaCore
from .resources import asset_path
from .settings_ui import SettingsPanel
from .tray import TrayController
from .ui_components import Card, EmptyState, MetricCard, ToastManager
from .ui_theme import apply_theme, configure_text, palette_for


PAGE_INFO = {
    "dashboard": ("Accueil", "Vue d’ensemble de la vie de Luma sur ce PC."),
    "chat": ("Discussion", "Parle normalement : la mémoire utile est rappelée automatiquement."),
    "projects": ("Projets", "Ce que Luma explore, prépare et attend de toi."),
    "memory": ("Mémoire", "Souvenirs inspectables, corrigibles et archivables."),
    "sleep": ("Sommeil", "Consolidation, compression et oubli réversible."),
    "center": ("Centre Luma", "Présence, interventions, permissions et sauvegardes sous ton contrôle."),
    "activity": ("Activité", "Observations autorisées, interventions et appels aux modèles."),
    "settings": ("Réglages", "Modèle, vie privée, autonomie et interface."),
}

NAV_ITEMS = [
    ("dashboard", "⌂", "Accueil"),
    ("chat", "✦", "Discussion"),
    ("projects", "▣", "Projets"),
    ("memory", "◈", "Mémoire"),
    ("sleep", "☾", "Sommeil"),
    ("center", "◎", "Centre Luma"),
    ("activity", "≋", "Activité"),
    ("settings", "⚙", "Réglages"),
]


def format_time(value: str | None, *, long: bool = False) -> str:
    if not value:
        return "—"
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone()
        return dt.strftime("%d/%m/%Y %H:%M" if long else "%H:%M")
    except (ValueError, TypeError):
        return str(value)[:16]


def clip(text: object, length: int = 90) -> str:
    value = " ".join(str(text or "").split())
    return value if len(value) <= length else value[: length - 1].rstrip() + "…"


def set_readonly_text(widget: tk.Text, text: str) -> None:
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.configure(state="disabled")


class LumaGUI:
    def __init__(self, root: tk.Tk, config_path: str = "config.toml", single_instance=None):
        self.root = root
        self.single_instance = single_instance
        self.core = LumaCore(config_path)
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.stop_event = threading.Event()
        self.current_page = "dashboard"
        self.pages: dict[str, ttk.Frame] = {}
        self.nav_buttons: dict[str, ttk.Button] = {}
        self.sleeping = False
        self.replying = False
        self.last_periodic_refresh = 0.0
        self.selected_project_id: int | None = None
        self.selected_memory_id: int | None = None
        self.selected_sleep_id: int | None = None
        self.tray: TrayController | None = None
        self.palette = palette_for(self.core.cfg.ui.theme)
        self.style = apply_theme(self.root, self.palette)
        self.toast = ToastManager(self.root, self.palette)

        self.root.title(f"{self.core.cfg.agent.name} — compagnon IA")
        self._set_window_icon()
        self.root.geometry(f"{self.core.cfg.ui.window_width}x{self.core.cfg.ui.window_height}")
        self.root.minsize(1020, 650)
        self._build_shell()
        self._bind_shortcuts()
        self.root.protocol("WM_DELETE_WINDOW", self.on_window_close)
        threading.Thread(target=self._agent_loop, daemon=True, name="luma-agent-loop").start()
        self.root.after(120, self._poll)
        self.root.after(500, self._start_tray)
        self.show_page("dashboard")
        if self.core.cfg.agent.start_minimized:
            self.root.after(450, self.on_window_close)

    def _set_window_icon(self):
        try:
            root_dir = Path(self.core.config_path).resolve().parent
            png = asset_path("luma.png", root_dir)
            ico = asset_path("luma.ico", root_dir)
            if png.exists():
                self._icon_image = tk.PhotoImage(file=str(png))
                self.root.iconphoto(True, self._icon_image)
            if ico.exists() and self.root.tk.call("tk", "windowingsystem") == "win32":
                self.root.iconbitmap(str(ico))
        except (tk.TclError, OSError):
            pass

    # ------------------------------------------------------------------
    # Shell and navigation
    # ------------------------------------------------------------------
    def _build_shell(self):
        for child in self.root.winfo_children():
            child.destroy()
        self.pages.clear()
        self.nav_buttons.clear()
        self.palette = palette_for(self.core.cfg.ui.theme)
        self.style = apply_theme(self.root, self.palette)
        self.toast = ToastManager(self.root, self.palette)

        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=0)
        self.root.grid_columnconfigure(1, weight=1)

        self.sidebar = ttk.Frame(self.root, style="Sidebar.TFrame", width=238)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_rowconfigure(2, weight=1)

        brand = ttk.Frame(self.sidebar, style="Sidebar.TFrame", padding=(18, 17, 12, 13))
        brand.grid(row=0, column=0, sticky="ew")
        avatar = tk.Canvas(brand, width=43, height=43, bg=self.palette.sidebar, highlightthickness=0)
        avatar.pack(side="left")
        avatar.create_oval(2, 2, 41, 41, fill=self.palette.accent, outline="")
        avatar.create_oval(17, 8, 36, 30, fill=self.palette.sidebar, outline="")
        avatar.create_oval(11, 13, 15, 17, fill=self.palette.text, outline="")
        labels = ttk.Frame(brand, style="Sidebar.TFrame")
        labels.pack(side="left", padx=(10, 0))
        self.brand_name_var = tk.StringVar(value=self.core.cfg.agent.name)
        ttk.Label(labels, textvariable=self.brand_name_var, style="Sidebar.TLabel", font=("Segoe UI Semibold", 14)).pack(anchor="w")
        ttk.Label(labels, text="compagnon local", style="SidebarMuted.TLabel", font=("Segoe UI", 8)).pack(anchor="w")

        ttk.Separator(self.sidebar).grid(row=1, column=0, sticky="ew", padx=14)
        nav = ttk.Frame(self.sidebar, style="Sidebar.TFrame", padding=(10, 13))
        nav.grid(row=2, column=0, sticky="nsew")
        for page, symbol, label in NAV_ITEMS:
            button = ttk.Button(nav, text=f"{symbol}   {label}", style="Sidebar.TButton", command=lambda p=page: self.show_page(p))
            button.pack(fill="x", pady=2)
            self.nav_buttons[page] = button

        footer = ttk.Frame(self.sidebar, style="Sidebar.TFrame", padding=(16, 12))
        footer.grid(row=3, column=0, sticky="ew")
        status_line = ttk.Frame(footer, style="Sidebar.TFrame")
        status_line.pack(fill="x")
        self.sidebar_dot = tk.Canvas(status_line, width=12, height=12, bg=self.palette.sidebar, highlightthickness=0)
        self.sidebar_dot.pack(side="left")
        self.sidebar_dot_id = self.sidebar_dot.create_oval(2, 2, 10, 10, fill=self.palette.success, outline="")
        self.sidebar_status_var = tk.StringVar(value="En fonctionnement")
        ttk.Label(status_line, textvariable=self.sidebar_status_var, style="SidebarMuted.TLabel", font=("Segoe UI", 8)).pack(side="left", padx=5)
        self.sidebar_provider_var = tk.StringVar(value="Modèle en attente")
        ttk.Label(footer, textvariable=self.sidebar_provider_var, style="SidebarMuted.TLabel", font=("Segoe UI", 8), wraplength=195).pack(anchor="w", pady=(5, 10))
        ttk.Button(footer, text="Quitter réellement", style="Sidebar.TButton", command=self.request_quit).pack(fill="x")

        main = ttk.Frame(self.root)
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_rowconfigure(1, weight=1)
        main.grid_columnconfigure(0, weight=1)

        topbar = ttk.Frame(main, style="Surface.TFrame", padding=(22, 10))
        topbar.grid(row=0, column=0, sticky="ew")
        topbar.grid_columnconfigure(1, weight=1)
        self.page_title_var = tk.StringVar(value="Accueil")
        self.page_subtitle_var = tk.StringVar(value="")
        title_box = ttk.Frame(topbar, style="Surface.TFrame")
        title_box.grid(row=0, column=0, sticky="w")
        ttk.Label(title_box, textvariable=self.page_title_var, style="Surface.TLabel", font=("Segoe UI Semibold", 15)).pack(anchor="w")
        ttk.Label(title_box, textvariable=self.page_subtitle_var, style="SurfaceMuted.TLabel", font=("Segoe UI", 8)).pack(anchor="w")

        self.top_status_var = tk.StringVar(value="Démarrage…")
        ttk.Label(topbar, textvariable=self.top_status_var, style="SurfaceMuted.TLabel", font=("Segoe UI", 8)).grid(row=0, column=1, sticky="e", padx=14)
        self.pause_btn = ttk.Button(topbar, text="Pause", style="Ghost.TButton", command=self.toggle_pause)
        self.pause_btn.grid(row=0, column=2, padx=4)
        self.sleep_btn = ttk.Button(topbar, text="☾ Dormir", style="Primary.TButton", command=self.sleep_now)
        self.sleep_btn.grid(row=0, column=3, padx=(4, 0))

        self.page_host = ttk.Frame(main, padding=(20, 18, 20, 20))
        self.page_host.grid(row=1, column=0, sticky="nsew")
        self.page_host.grid_rowconfigure(0, weight=1)
        self.page_host.grid_columnconfigure(0, weight=1)

        self._build_dashboard_page()
        self._build_chat_page()
        self._build_projects_page()
        self._build_memory_page()
        self._build_sleep_page()
        self._build_center_page()
        self._build_activity_page()
        self._build_settings_page()

    def _new_page(self, name: str) -> ttk.Frame:
        frame = ttk.Frame(self.page_host)
        frame.grid(row=0, column=0, sticky="nsew")
        self.pages[name] = frame
        return frame

    def show_page(self, page: str):
        if page not in self.pages:
            return
        self.current_page = page
        title, subtitle = PAGE_INFO[page]
        self.page_title_var.set(title)
        self.page_subtitle_var.set(subtitle)
        self.pages[page].tkraise()
        for key, button in self.nav_buttons.items():
            button.configure(style="SidebarActive.TButton" if key == page else "Sidebar.TButton")
        self.refresh_page(page)
        if page == "chat":
            self.root.after(80, self.chat_input.focus_set)

    def _bind_shortcuts(self):
        self.root.bind_all("<Control-k>", lambda _e: self.show_page("chat"))
        self.root.bind_all("<Control-comma>", lambda _e: self.show_page("settings"))
        self.root.bind_all("<Control-Shift-P>", lambda _e: self.toggle_pause())
        self.root.bind_all("<F5>", lambda _e: self.refresh_page(self.current_page))
        self.root.bind_all("<Escape>", lambda _e: self.show_page("dashboard") if self.current_page != "dashboard" else None)

    # ------------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------------
    def _build_dashboard_page(self):
        page = self._new_page("dashboard")
        page.grid_rowconfigure(2, weight=1)
        page.grid_columnconfigure(0, weight=1)

        greeting = ttk.Frame(page)
        greeting.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        self.greeting_var = tk.StringVar(value="Bonjour")
        ttk.Label(greeting, textvariable=self.greeting_var, style="Title.TLabel").pack(anchor="w")
        self.dashboard_summary_var = tk.StringVar(value="Luma rassemble son état…")
        ttk.Label(greeting, textvariable=self.dashboard_summary_var, style="Subtitle.TLabel").pack(anchor="w", pady=(2, 0))

        metrics = ttk.Frame(page)
        metrics.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        for col in range(4):
            metrics.grid_columnconfigure(col, weight=1, uniform="metric")
        self.metric_memories = MetricCard(metrics, self.palette, "Souvenirs actifs", symbol="◈")
        self.metric_projects = MetricCard(metrics, self.palette, "Projets", symbol="▣")
        self.metric_pending = MetricCard(metrics, self.palette, "À consolider", symbol="☾")
        self.metric_calls = MetricCard(metrics, self.palette, "Appels aujourd’hui", symbol="✦")
        for index, card in enumerate((self.metric_memories, self.metric_projects, self.metric_pending, self.metric_calls)):
            card.grid(row=0, column=index, sticky="nsew", padx=(0 if index == 0 else 6, 0 if index == 3 else 6))

        body = ttk.Frame(page)
        body.grid(row=2, column=0, sticky="nsew")
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=5)
        body.grid_columnconfigure(1, weight=3)

        activity_card = Card(body, self.palette, padx=15, pady=14)
        activity_card.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        activity_card.grid_rowconfigure(1, weight=1)
        activity_card.grid_columnconfigure(0, weight=1)
        activity_header = tk.Frame(activity_card, bg=self.palette.surface)
        activity_header.grid(row=0, column=0, sticky="ew", pady=(0, 9))
        tk.Label(activity_header, text="Activité récente", bg=self.palette.surface, fg=self.palette.text, font=("Segoe UI Semibold", 12)).pack(side="left")
        ttk.Button(activity_header, text="Tout voir", style="Ghost.TButton", command=lambda: self.show_page("activity")).pack(side="right")
        self.dashboard_activity = ttk.Treeview(activity_card, columns=("time", "type", "content"), show="headings", height=12)
        self.dashboard_activity.heading("time", text="Heure")
        self.dashboard_activity.heading("type", text="Type")
        self.dashboard_activity.heading("content", text="Événement")
        self.dashboard_activity.column("time", width=70, anchor="w", stretch=False)
        self.dashboard_activity.column("type", width=105, anchor="w", stretch=False)
        self.dashboard_activity.column("content", width=500, anchor="w")
        self.dashboard_activity.grid(row=1, column=0, sticky="nsew")

        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=1)

        focus_card = Card(right, self.palette, padx=16, pady=14)
        focus_card.grid(row=0, column=0, sticky="nsew", pady=(0, 7))
        tk.Label(focus_card, text="Projet au premier plan", bg=self.palette.surface, fg=self.palette.text, font=("Segoe UI Semibold", 12)).pack(anchor="w")
        self.focus_title_var = tk.StringVar(value="Aucun projet actif")
        tk.Label(focus_card, textvariable=self.focus_title_var, bg=self.palette.surface, fg=self.palette.text, font=("Segoe UI Semibold", 13), wraplength=250, justify="left").pack(anchor="w", pady=(15, 5))
        self.focus_detail_var = tk.StringVar(value="Luma attend qu’un sujet revienne assez souvent ou que tu crées un projet.")
        tk.Label(focus_card, textvariable=self.focus_detail_var, bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI", 9), wraplength=250, justify="left").pack(anchor="w")
        self.focus_progress = ttk.Progressbar(focus_card, maximum=100)
        self.focus_progress.pack(fill="x", pady=(16, 6))
        self.focus_progress_var = tk.StringVar(value="0 %")
        tk.Label(focus_card, textvariable=self.focus_progress_var, bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI", 8)).pack(anchor="e")
        ttk.Button(focus_card, text="Ouvrir les projets", style="Primary.TButton", command=lambda: self.show_page("projects")).pack(anchor="w", pady=(14, 0))

        quick_card = Card(right, self.palette, padx=16, pady=14)
        quick_card.grid(row=1, column=0, sticky="ew", pady=(7, 0))
        tk.Label(quick_card, text="Actions rapides", bg=self.palette.surface, fg=self.palette.text, font=("Segoe UI Semibold", 12)).pack(anchor="w", pady=(0, 9))
        buttons = tk.Frame(quick_card, bg=self.palette.surface)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Parler à Luma", style="Ghost.TButton", command=lambda: self.show_page("chat")).pack(fill="x", pady=3)
        ttk.Button(buttons, text="Créer un projet", style="Ghost.TButton", command=self.open_create_project_dialog).pack(fill="x", pady=3)
        ttk.Button(buttons, text="Dormir maintenant", style="Ghost.TButton", command=self.sleep_now).pack(fill="x", pady=3)
        ttk.Button(buttons, text="Ouvrir le Centre Luma", style="Ghost.TButton", command=lambda: self.show_page("center")).pack(fill="x", pady=3)

    def refresh_dashboard(self):
        snap = self.core.dashboard_snapshot()
        hour = datetime.now().hour
        greeting = "Bonsoir" if hour >= 18 else "Bonjour" if hour >= 5 else "Il est tard"
        self.greeting_var.set(f"{greeting}, {self.core.cfg.agent.owner_name}")
        if snap["observation_paused"]:
            summary = "L’observation est en pause. La discussion et la mémoire restent disponibles."
        elif snap["waiting_projects"]:
            summary = f"{self.core.cfg.agent.name} attend ton aide sur {snap['waiting_projects']} projet(s)."
        elif snap["pending"]:
            summary = f"Tout fonctionne. {snap['pending']} observation(s) seront consolidées au prochain sommeil."
        else:
            summary = "Tout fonctionne et la mémoire de travail est à jour."
        self.dashboard_summary_var.set(summary)
        self.metric_memories.set(snap["memories"], f"{snap['archived']} souvenir(s) archivé(s)")
        self.metric_projects.set(snap["projects"], f"{snap['waiting_projects']} en attente de toi")
        self.metric_pending.set(snap["pending"], "observations encore non consolidées")
        ok = snap["calls_ok_today"]
        total = snap["calls_today"]
        self.metric_calls.set(total, f"{ok}/{total} appel(s) réussi(s)" if total else "aucun appel au modèle")
        for row in self.dashboard_activity.get_children():
            self.dashboard_activity.delete(row)
        for item in self.core.recent_activity(18):
            self.dashboard_activity.insert("", "end", values=(format_time(item["created_at"]), item["category"], clip(item["content"], 105)))
        projects = self.core.projects.active_projects()
        if projects:
            project = projects[0]
            progress = round(float(project["progress"]) * 100)
            self.focus_title_var.set(project["title"])
            detail = project.get("waiting_for") or project.get("next_step") or project["purpose"]
            self.focus_detail_var.set(detail)
            self.focus_progress.configure(value=progress)
            self.focus_progress_var.set(f"{progress} % — {self._project_status_label(project['status'])}")
        else:
            self.focus_title_var.set("Aucun projet actif")
            self.focus_detail_var.set("Luma attend qu’un sujet revienne assez souvent ou que tu crées un projet manuellement.")
            self.focus_progress.configure(value=0)
            self.focus_progress_var.set("0 %")

    # ------------------------------------------------------------------
    # Chat
    # ------------------------------------------------------------------
    def _build_chat_page(self):
        page = self._new_page("chat")
        page.grid_rowconfigure(1, weight=1)
        page.grid_columnconfigure(0, weight=1)

        toolbar = ttk.Frame(page)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.chat_provider_var = tk.StringVar(value="Le modèle sera choisi au premier message")
        ttk.Label(toolbar, textvariable=self.chat_provider_var, style="Subtitle.TLabel").pack(side="left")
        ttk.Button(toolbar, text="Nouveau repère", style="Ghost.TButton", command=self.add_chat_marker).pack(side="right")
        ttk.Button(toolbar, text="Rafraîchir", style="Ghost.TButton", command=self.refresh_chat).pack(side="right", padx=6)

        chat_card = Card(page, self.palette, padx=0, pady=0)
        chat_card.grid(row=1, column=0, sticky="nsew")
        chat_card.grid_rowconfigure(0, weight=1)
        chat_card.grid_columnconfigure(0, weight=1)
        self.chat_text = tk.Text(chat_card, wrap="word", padx=22, pady=18, spacing1=3, spacing2=2, spacing3=8, font=("Segoe UI", 10))
        configure_text(self.chat_text, self.palette, readonly=True)
        self.chat_text.configure(highlightthickness=0)
        chat_scroll = ttk.Scrollbar(chat_card, command=self.chat_text.yview)
        self.chat_text.configure(yscrollcommand=chat_scroll.set)
        self.chat_text.grid(row=0, column=0, sticky="nsew")
        chat_scroll.grid(row=0, column=1, sticky="ns")
        self.chat_text.tag_configure("user_name", foreground=self.palette.accent, font=("Segoe UI Semibold", 9), spacing1=12)
        self.chat_text.tag_configure("assistant_name", foreground=self.palette.success, font=("Segoe UI Semibold", 9), spacing1=12)
        self.chat_text.tag_configure("system_name", foreground=self.palette.warning, font=("Segoe UI Semibold", 9), spacing1=12)
        self.chat_text.tag_configure("user_body", background=self.palette.user_bubble, foreground=self.palette.text, lmargin1=16, lmargin2=16, rmargin=80, spacing1=6, spacing3=11)
        self.chat_text.tag_configure("assistant_body", background=self.palette.assistant_bubble, foreground=self.palette.text, lmargin1=16, lmargin2=16, rmargin=35, spacing1=6, spacing3=11)
        self.chat_text.tag_configure("system_body", foreground=self.palette.muted, justify="center", spacing1=5, spacing3=5)
        self.chat_text.tag_configure("meta", foreground=self.palette.muted, font=("Segoe UI", 7))

        composer = Card(page, self.palette, padx=12, pady=10)
        composer.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        composer.grid_columnconfigure(0, weight=1)
        self.chat_input = tk.Text(composer, height=3, wrap="word", font=("Segoe UI", 10), padx=8, pady=7)
        configure_text(self.chat_input, self.palette)
        self.chat_input.grid(row=0, column=0, rowspan=2, sticky="ew")
        self.chat_input.bind("<Return>", self._chat_enter)
        self.chat_input.bind("<Shift-Return>", lambda _e: None)
        self.send_btn = ttk.Button(composer, text="Envoyer", style="Primary.TButton", command=self.send)
        self.send_btn.grid(row=0, column=1, sticky="ew", padx=(10, 0))
        ttk.Button(composer, text="Mémoriser", style="Ghost.TButton", command=self.remember_chat_input).grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(5, 0))
        self.chat_hint_var = tk.StringVar(value="Entrée pour envoyer · Maj+Entrée pour une nouvelle ligne")
        tk.Label(composer, textvariable=self.chat_hint_var, bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI", 7)).grid(row=2, column=0, sticky="w", pady=(5, 0))

    def _chat_enter(self, event):
        if event.state & 0x0001:  # Shift
            return None
        self.send()
        return "break"

    def _append_chat(self, role: str, content: str, created_at: str | None = None, provider: str | None = None, model: str | None = None):
        self.chat_text.configure(state="normal")
        if role == "user":
            name = "Vous"
            name_tag, body_tag = "user_name", "user_body"
        elif role == "assistant":
            name = self.core.cfg.agent.name
            name_tag, body_tag = "assistant_name", "assistant_body"
        else:
            name = "Système"
            name_tag, body_tag = "system_name", "system_body"
        timestamp = format_time(created_at) if created_at else datetime.now().strftime("%H:%M")
        self.chat_text.insert("end", f"{name}  ", name_tag)
        meta = timestamp
        if provider:
            meta += f" · {provider}"
            if model:
                meta += f"/{model}"
        self.chat_text.insert("end", meta + "\n", "meta")
        self.chat_text.insert("end", content.strip() + "\n", body_tag)
        self.chat_text.configure(state="disabled")
        self.chat_text.see("end")

    def refresh_chat(self):
        self.chat_text.configure(state="normal")
        self.chat_text.delete("1.0", "end")
        self.chat_text.configure(state="disabled")
        rows = self.core.conversation_history(120)
        if not rows:
            self._append_chat("system", f"Je suis {self.core.cfg.agent.name}. Tu peux me parler, me demander de retenir quelque chose ou ouvrir un projet.")
        else:
            for row in rows:
                self._append_chat(row["role"], row["content"], row["created_at"], row.get("provider"), row.get("model"))
        status = self.core.status()
        self.chat_provider_var.set(f"Dernier cerveau : {status['provider']} / {status['model']}")

    def send(self):
        if self.replying:
            return
        text = self.chat_input.get("1.0", "end").strip()
        if not text:
            return
        self.chat_input.delete("1.0", "end")
        self._append_chat("user", text)
        self.replying = True
        self.send_btn.configure(state="disabled", text="Réflexion…")
        self.chat_hint_var.set("Luma prépare sa réponse…")
        threading.Thread(target=self._reply_worker, args=(text,), daemon=True, name="luma-reply").start()

    def _reply_worker(self, text: str):
        try:
            answer = self.core.dialogue.reply(text)
            self.events.put(("reply", answer))
        except Exception as exc:
            self.events.put(("reply_error", str(exc)))

    def remember_chat_input(self):
        text = self.chat_input.get("1.0", "end").strip()
        if not text:
            self.toast.show("Mémoire", "Écris d’abord ce que Luma doit retenir.", "warning")
            return
        self.chat_input.delete("1.0", "end")
        explicit = f"Souviens-toi que {text}"
        self._append_chat("user", explicit)
        self.replying = True
        self.send_btn.configure(state="disabled", text="Mémorisation…")
        threading.Thread(target=self._reply_worker, args=(explicit,), daemon=True).start()

    def add_chat_marker(self):
        self._append_chat("system", "Nouveau repère visuel. L’historique durable reste conservé.")

    # ------------------------------------------------------------------
    # Projects
    # ------------------------------------------------------------------
    def _build_projects_page(self):
        page = self._new_page("projects")
        page.grid_rowconfigure(1, weight=1)
        page.grid_columnconfigure(0, weight=1)
        tools = ttk.Frame(page)
        tools.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.project_filter_var = tk.StringVar(value="Tous")
        ttk.Label(tools, text="Afficher").pack(side="left")
        combo = ttk.Combobox(tools, textvariable=self.project_filter_var, values=["Tous", "Actifs", "En attente", "En pause", "Terminés"], state="readonly", width=14)
        combo.pack(side="left", padx=8)
        combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_projects())
        ttk.Button(tools, text="Créer un projet", style="Primary.TButton", command=self.open_create_project_dialog).pack(side="right")
        ttk.Button(tools, text="Actualiser", style="Ghost.TButton", command=self.refresh_projects).pack(side="right", padx=8)

        pane = tk.PanedWindow(page, orient="horizontal", sashwidth=6, sashrelief="flat", bg=self.palette.bg, bd=0)
        pane.grid(row=1, column=0, sticky="nsew")
        left = Card(pane, self.palette, padx=12, pady=12)
        right = Card(pane, self.palette, padx=15, pady=14)
        pane.add(left, minsize=330, width=390)
        pane.add(right, minsize=500)

        tk.Label(left, text="Liste des projets", bg=self.palette.surface, fg=self.palette.text, font=("Segoe UI Semibold", 12)).pack(anchor="w", pady=(0, 9))
        self.project_tree = ttk.Treeview(left, columns=("status", "progress"), show="tree headings", selectmode="browse")
        self.project_tree.heading("#0", text="Projet")
        self.project_tree.heading("status", text="État")
        self.project_tree.heading("progress", text="Progression")
        self.project_tree.column("#0", width=235)
        self.project_tree.column("status", width=90, stretch=False)
        self.project_tree.column("progress", width=85, stretch=False, anchor="e")
        scroll = ttk.Scrollbar(left, command=self.project_tree.yview)
        self.project_tree.configure(yscrollcommand=scroll.set)
        self.project_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.project_tree.bind("<<TreeviewSelect>>", self._select_project)

        self.project_empty = EmptyState(right, self.palette, "Sélectionne un projet", "Tu verras ici son but, sa prochaine étape et toute sa chronologie.", "Créer un projet", self.open_create_project_dialog)
        self.project_empty.pack(fill="both", expand=True)
        self.project_detail = tk.Frame(right, bg=self.palette.surface)
        self.project_detail.grid_columnconfigure(0, weight=1)
        self.project_title_var = tk.StringVar()
        self.project_meta_var = tk.StringVar()
        tk.Label(self.project_detail, textvariable=self.project_title_var, bg=self.palette.surface, fg=self.palette.text, font=("Segoe UI Semibold", 17), wraplength=650, justify="left").grid(row=0, column=0, sticky="w")
        tk.Label(self.project_detail, textvariable=self.project_meta_var, bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI", 8)).grid(row=1, column=0, sticky="w", pady=(3, 12))
        self.project_progress = ttk.Progressbar(self.project_detail, maximum=100)
        self.project_progress.grid(row=2, column=0, sticky="ew")
        self.project_progress_label = tk.StringVar()
        tk.Label(self.project_detail, textvariable=self.project_progress_label, bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI", 8)).grid(row=3, column=0, sticky="e", pady=(3, 10))
        tk.Label(self.project_detail, text="But", bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI Semibold", 8)).grid(row=4, column=0, sticky="w")
        self.project_purpose = tk.Text(self.project_detail, height=4, wrap="word", font=("Segoe UI", 9), padx=8, pady=8)
        configure_text(self.project_purpose, self.palette, readonly=True)
        self.project_purpose.grid(row=5, column=0, sticky="ew", pady=(4, 10))
        self.project_next_var = tk.StringVar()
        self.project_waiting_var = tk.StringVar()
        next_box = tk.Frame(self.project_detail, bg=self.palette.surface_alt, padx=11, pady=9)
        next_box.grid(row=6, column=0, sticky="ew", pady=(0, 10))
        tk.Label(next_box, text="PROCHAINE ÉTAPE", bg=self.palette.surface_alt, fg=self.palette.accent, font=("Segoe UI Semibold", 8)).pack(anchor="w")
        tk.Label(next_box, textvariable=self.project_next_var, bg=self.palette.surface_alt, fg=self.palette.text, font=("Segoe UI", 9), wraplength=620, justify="left").pack(anchor="w", pady=(3, 0))
        tk.Label(next_box, textvariable=self.project_waiting_var, bg=self.palette.surface_alt, fg=self.palette.warning, font=("Segoe UI", 8), wraplength=620, justify="left").pack(anchor="w", pady=(4, 0))

        action_row = tk.Frame(self.project_detail, bg=self.palette.surface)
        action_row.grid(row=7, column=0, sticky="ew", pady=(0, 10))
        self.project_pause_btn = ttk.Button(action_row, text="Mettre en pause", command=self.toggle_project_pause)
        self.project_pause_btn.pack(side="left")
        ttk.Button(action_row, text="Modifier", command=self.open_edit_project_dialog).pack(side="left", padx=6)
        ttk.Button(action_row, text="Terminer", command=self.finish_project).pack(side="left")
        tk.Label(self.project_detail, text="Chronologie", bg=self.palette.surface, fg=self.palette.text, font=("Segoe UI Semibold", 11)).grid(row=8, column=0, sticky="w", pady=(0, 6))
        self.project_events_tree = ttk.Treeview(self.project_detail, columns=("time", "type", "content"), show="headings", height=7)
        for col, title, width in (("time", "Date", 105), ("type", "Type", 95), ("content", "Événement", 420)):
            self.project_events_tree.heading(col, text=title)
            self.project_events_tree.column(col, width=width, stretch=col == "content")
        self.project_events_tree.grid(row=9, column=0, sticky="nsew")
        self.project_detail.grid_rowconfigure(9, weight=1)
        guidance = tk.Frame(self.project_detail, bg=self.palette.surface)
        guidance.grid(row=10, column=0, sticky="ew", pady=(10, 0))
        guidance.grid_columnconfigure(0, weight=1)
        self.project_guidance = ttk.Entry(guidance)
        self.project_guidance.grid(row=0, column=0, sticky="ew")
        self.project_guidance.bind("<Return>", lambda _e: self.send_project_guidance())
        ttk.Button(guidance, text="Donner la consigne", style="Primary.TButton", command=self.send_project_guidance).grid(row=0, column=1, padx=(8, 0))

    def _project_status_label(self, status: str) -> str:
        return {"active": "actif", "waiting_user": "attente", "paused": "pause", "proposed": "proposé", "done": "terminé"}.get(status, status)

    def refresh_projects(self):
        selected = self.selected_project_id
        for item in self.project_tree.get_children():
            self.project_tree.delete(item)
        mode = self.project_filter_var.get()
        projects = self.core.projects.all_projects(include_done=True)
        allowed = {
            "Actifs": {"active", "proposed"},
            "En attente": {"waiting_user"},
            "En pause": {"paused"},
            "Terminés": {"done"},
        }.get(mode)
        for project in projects:
            if allowed is not None and project["status"] not in allowed:
                continue
            progress = round(float(project["progress"]) * 100)
            self.project_tree.insert("", "end", iid=str(project["id"]), text=project["title"], values=(self._project_status_label(project["status"]), f"{progress} %"))
        if selected and self.project_tree.exists(str(selected)):
            self.project_tree.selection_set(str(selected))
            self._show_project(selected)
        elif self.project_tree.get_children():
            first = self.project_tree.get_children()[0]
            self.project_tree.selection_set(first)
            self._show_project(int(first))
        else:
            self.selected_project_id = None
            self.project_detail.pack_forget()
            self.project_empty.pack(fill="both", expand=True)

    def _select_project(self, _event=None):
        selected = self.project_tree.selection()
        if selected:
            self._show_project(int(selected[0]))

    def _show_project(self, project_id: int):
        project = self.core.projects.get_project(project_id)
        if not project:
            return
        self.selected_project_id = project_id
        self.project_empty.pack_forget()
        self.project_detail.pack(fill="both", expand=True)
        progress = round(float(project["progress"]) * 100)
        self.project_title_var.set(project["title"])
        self.project_meta_var.set(f"Projet #{project_id} · {self._project_status_label(project['status'])} · priorité {float(project['priority']):.2f} · créé le {format_time(project['created_at'], long=True)}")
        self.project_progress.configure(value=progress)
        self.project_progress_label.set(f"{progress} %")
        set_readonly_text(self.project_purpose, project["purpose"])
        self.project_next_var.set(project.get("next_step") or "Aucune étape définie.")
        self.project_waiting_var.set(f"Attend de toi : {project['waiting_for']}" if project.get("waiting_for") else "")
        self.project_pause_btn.configure(text="Reprendre" if project["status"] == "paused" else "Mettre en pause", state="disabled" if project["status"] == "done" else "normal")
        for item in self.project_events_tree.get_children():
            self.project_events_tree.delete(item)
        for event in self.core.projects.project_events(project_id, 80):
            self.project_events_tree.insert("", "end", values=(format_time(event["created_at"], long=True), event["event_type"], clip(event["content"], 150)))

    def open_create_project_dialog(self):
        self._project_dialog(None)

    def open_edit_project_dialog(self):
        if self.selected_project_id is not None:
            self._project_dialog(self.selected_project_id)

    def _project_dialog(self, project_id: int | None):
        current = self.core.projects.get_project(project_id) if project_id else None
        window = tk.Toplevel(self.root)
        window.title("Modifier le projet" if current else "Créer un projet")
        window.geometry("620x560")
        window.configure(bg=self.palette.bg)
        window.transient(self.root)
        outer = ttk.Frame(window, padding=18)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Modifier le projet" if current else "Nouveau projet", font=("Segoe UI Semibold", 17)).pack(anchor="w")
        ttk.Label(outer, text="Luma pourra l’analyser et préparer des étapes, sans exécuter d’action risquée.", style="Subtitle.TLabel", wraplength=560).pack(anchor="w", pady=(3, 14))
        title_var = tk.StringVar(value=current["title"] if current else "")
        next_var = tk.StringVar(value=current.get("next_step") if current else "")
        priority_var = tk.DoubleVar(value=float(current["priority"]) if current else 0.6)
        ttk.Label(outer, text="Titre").pack(anchor="w")
        ttk.Entry(outer, textvariable=title_var).pack(fill="x", pady=(4, 10))
        ttk.Label(outer, text="But").pack(anchor="w")
        purpose = tk.Text(outer, height=8, wrap="word", padx=8, pady=8)
        configure_text(purpose, self.palette)
        purpose.pack(fill="both", expand=True, pady=(4, 10))
        purpose.insert("1.0", current["purpose"] if current else "")
        ttk.Label(outer, text="Prochaine étape").pack(anchor="w")
        ttk.Entry(outer, textvariable=next_var).pack(fill="x", pady=(4, 10))
        priority_row = ttk.Frame(outer)
        priority_row.pack(fill="x")
        ttk.Label(priority_row, text="Priorité 0–1").pack(side="left")
        ttk.Spinbox(priority_row, from_=0, to=1, increment=0.05, width=8, textvariable=priority_var).pack(side="left", padx=8)
        status_var = tk.StringVar()
        ttk.Label(outer, textvariable=status_var, style="Subtitle.TLabel").pack(anchor="w", pady=(10, 0))
        def save():
            title = title_var.get().strip()
            goal = purpose.get("1.0", "end").strip()
            next_step = next_var.get().strip()
            if not title or not goal or not next_step:
                status_var.set("Titre, but et prochaine étape sont obligatoires.")
                return
            if current:
                self.core.projects.update_project(project_id, title=title, purpose=goal, next_step=next_step, priority=priority_var.get())
                target = project_id
            else:
                target = self.core.projects.create_project(title, goal, next_step, origin="user", priority=priority_var.get())
            self.selected_project_id = target
            self.refresh_projects()
            self.refresh_dashboard()
            window.destroy()
            self.toast.show("Projet", "Projet enregistré.", "success")
        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Annuler", command=window.destroy).pack(side="right")
        ttk.Button(buttons, text="Enregistrer", style="Primary.TButton", command=save).pack(side="right", padx=8)

    def toggle_project_pause(self):
        if self.selected_project_id is None:
            return
        project = self.core.projects.get_project(self.selected_project_id)
        if not project or project["status"] == "done":
            return
        target = "active" if project["status"] == "paused" else "paused"
        self.core.projects.set_status(self.selected_project_id, target)
        self.refresh_projects()
        self.toast.show("Projet", "Projet repris." if target == "active" else "Projet mis en pause.", "success")

    def finish_project(self):
        if self.selected_project_id is None:
            return
        project = self.core.projects.get_project(self.selected_project_id)
        if not project or project["status"] == "done":
            return
        if messagebox.askyesno("Terminer le projet", f"Marquer « {project['title']} » comme terminé ?", parent=self.root):
            self.core.projects.set_status(self.selected_project_id, "done")
            self.refresh_projects()
            self.refresh_dashboard()

    def send_project_guidance(self):
        if self.selected_project_id is None:
            return
        text = self.project_guidance.get().strip()
        if not text:
            return
        if self.core.projects.apply_guidance(self.selected_project_id, text):
            self.project_guidance.delete(0, "end")
            self._show_project(self.selected_project_id)
            self.toast.show("Consigne transmise", "Luma l’utilisera pour la prochaine étape du projet.", "success")

    # ------------------------------------------------------------------
    # Memory
    # ------------------------------------------------------------------
    def _build_memory_page(self):
        page = self._new_page("memory")
        page.grid_rowconfigure(1, weight=1)
        page.grid_columnconfigure(0, weight=1)
        toolbar = ttk.Frame(page)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        toolbar.grid_columnconfigure(0, weight=1)
        self.memory_search_var = tk.StringVar()
        search = ttk.Entry(toolbar, textvariable=self.memory_search_var)
        search.grid(row=0, column=0, sticky="ew")
        search.bind("<KeyRelease>", lambda _e: self.refresh_memory())
        self.memory_type_var = tk.StringVar(value="Tous les types")
        type_combo = ttk.Combobox(toolbar, textvariable=self.memory_type_var, state="readonly", width=18)
        type_combo.grid(row=0, column=1, padx=8)
        type_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_memory())
        self.memory_type_combo = type_combo
        self.memory_state_var = tk.StringVar(value="Actifs")
        state_combo = ttk.Combobox(toolbar, textvariable=self.memory_state_var, values=["Actifs", "Archivés", "Tous"], state="readonly", width=11)
        state_combo.grid(row=0, column=2)
        state_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_memory())
        ttk.Button(toolbar, text="Nouveau souvenir", style="Primary.TButton", command=self.open_new_memory_dialog).grid(row=0, column=3, padx=(8, 0))

        pane = tk.PanedWindow(page, orient="horizontal", sashwidth=6, bg=self.palette.bg, bd=0)
        pane.grid(row=1, column=0, sticky="nsew")
        left = Card(pane, self.palette, padx=12, pady=12)
        right = Card(pane, self.palette, padx=15, pady=14)
        pane.add(left, minsize=410, width=500)
        pane.add(right, minsize=430)
        self.memory_tree = ttk.Treeview(left, columns=("type", "confidence", "state"), show="tree headings", selectmode="browse")
        self.memory_tree.heading("#0", text="Souvenir")
        self.memory_tree.heading("type", text="Type")
        self.memory_tree.heading("confidence", text="Confiance")
        self.memory_tree.heading("state", text="État")
        self.memory_tree.column("#0", width=280)
        self.memory_tree.column("type", width=105, stretch=False)
        self.memory_tree.column("confidence", width=85, stretch=False, anchor="e")
        self.memory_tree.column("state", width=75, stretch=False)
        scroll = ttk.Scrollbar(left, command=self.memory_tree.yview)
        self.memory_tree.configure(yscrollcommand=scroll.set)
        self.memory_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.memory_tree.bind("<<TreeviewSelect>>", self._select_memory)

        self.memory_empty = EmptyState(right, self.palette, "Sélectionne un souvenir", "Tu peux vérifier son origine, le corriger ou l’archiver sans le supprimer.", "Créer un souvenir explicite", self.open_new_memory_dialog)
        self.memory_empty.pack(fill="both", expand=True)
        self.memory_detail = tk.Frame(right, bg=self.palette.surface)
        self.memory_detail.grid_columnconfigure(0, weight=1)
        self.memory_detail.grid_rowconfigure(6, weight=1)
        self.memory_id_var = tk.StringVar()
        self.memory_meta_var = tk.StringVar()
        tk.Label(self.memory_detail, textvariable=self.memory_id_var, bg=self.palette.surface, fg=self.palette.accent, font=("Segoe UI Semibold", 8)).grid(row=0, column=0, sticky="w")
        self.memory_title_entry = ttk.Entry(self.memory_detail, font=("Segoe UI Semibold", 13))
        self.memory_title_entry.grid(row=1, column=0, sticky="ew", pady=(4, 3))
        tk.Label(self.memory_detail, textvariable=self.memory_meta_var, bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI", 8), wraplength=620, justify="left").grid(row=2, column=0, sticky="w", pady=(0, 11))
        confidence_box = tk.Frame(self.memory_detail, bg=self.palette.surface)
        confidence_box.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        self.memory_confidence = ttk.Progressbar(confidence_box, maximum=100)
        self.memory_confidence.pack(side="left", fill="x", expand=True)
        self.memory_confidence_var = tk.StringVar()
        tk.Label(confidence_box, textvariable=self.memory_confidence_var, bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI", 8)).pack(side="right", padx=(8, 0))
        tk.Label(self.memory_detail, text="Contenu", bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI Semibold", 8)).grid(row=4, column=0, sticky="w")
        self.memory_content = tk.Text(self.memory_detail, height=11, wrap="word", padx=9, pady=9)
        configure_text(self.memory_content, self.palette)
        self.memory_content.grid(row=5, column=0, sticky="nsew", pady=(4, 10))
        tk.Label(self.memory_detail, text="Liens et provenance", bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI Semibold", 8)).grid(row=6, column=0, sticky="sw")
        self.memory_links = tk.Text(self.memory_detail, height=5, wrap="word", padx=8, pady=8, font=("Segoe UI", 8))
        configure_text(self.memory_links, self.palette, readonly=True)
        self.memory_links.grid(row=7, column=0, sticky="ew", pady=(4, 10))
        buttons = tk.Frame(self.memory_detail, bg=self.palette.surface)
        buttons.grid(row=8, column=0, sticky="ew")
        ttk.Button(buttons, text="Enregistrer la correction", style="Primary.TButton", command=self.save_memory_edit).pack(side="left")
        self.memory_archive_btn = ttk.Button(buttons, text="Archiver", command=self.toggle_memory_archive)
        self.memory_archive_btn.pack(side="left", padx=8)

    def refresh_memory(self):
        selected = self.selected_memory_id
        types = [row["memory_type"] for row in self.core.db.query("SELECT DISTINCT memory_type FROM memories ORDER BY memory_type")]
        values = ["Tous les types"] + types
        self.memory_type_combo.configure(values=values)
        if self.memory_type_var.get() not in values:
            self.memory_type_var.set("Tous les types")
        clauses = []
        params: list[object] = []
        search = self.memory_search_var.get().strip()
        if search:
            clauses.append("(title LIKE ? OR content LIKE ? OR tags LIKE ?)")
            token = f"%{search}%"
            params.extend([token, token, token])
        if self.memory_type_var.get() != "Tous les types":
            clauses.append("memory_type=?")
            params.append(self.memory_type_var.get())
        state = self.memory_state_var.get()
        if state == "Actifs":
            clauses.append("archived=0")
        elif state == "Archivés":
            clauses.append("archived=1")
        where = "WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self.core.db.query(f"SELECT * FROM memories {where} ORDER BY importance DESC,updated_at DESC LIMIT 500", tuple(params))
        for item in self.memory_tree.get_children():
            self.memory_tree.delete(item)
        for row in rows:
            self.memory_tree.insert("", "end", iid=str(row["id"]), text=row["title"], values=(row["memory_type"], f"{float(row['confidence'])*100:.0f} %", "archivé" if row["archived"] else "actif"))
        if selected and self.memory_tree.exists(str(selected)):
            self.memory_tree.selection_set(str(selected))
            self._show_memory(selected)
        elif self.memory_tree.get_children():
            first = self.memory_tree.get_children()[0]
            self.memory_tree.selection_set(first)
            self._show_memory(int(first))
        else:
            self.selected_memory_id = None
            self.memory_detail.pack_forget()
            self.memory_empty.pack(fill="both", expand=True)

    def _select_memory(self, _event=None):
        selected = self.memory_tree.selection()
        if selected:
            self._show_memory(int(selected[0]))

    def _show_memory(self, memory_id: int):
        row = self.core.db.one("SELECT * FROM memories WHERE id=?", (memory_id,))
        if not row:
            return
        self.selected_memory_id = memory_id
        self.memory_empty.pack_forget()
        self.memory_detail.pack(fill="both", expand=True)
        self.memory_id_var.set(f"SOUVENIR #{memory_id} · {row['memory_type']}")
        self.memory_title_entry.delete(0, "end")
        self.memory_title_entry.insert(0, row["title"])
        tags = []
        try:
            tags = json.loads(row["tags"])
        except (json.JSONDecodeError, TypeError):
            pass
        self.memory_meta_var.set(f"Créé le {format_time(row['created_at'], long=True)} · modifié le {format_time(row['updated_at'], long=True)} · importance {float(row['importance']):.2f} · accès {row['access_count']}" + (f" · tags : {', '.join(tags)}" if tags else ""))
        confidence = round(float(row["confidence"]) * 100)
        self.memory_confidence.configure(value=confidence)
        self.memory_confidence_var.set(f"confiance {confidence} %")
        self.memory_content.delete("1.0", "end")
        self.memory_content.insert("1.0", row["content"])
        links = self.core.db.query(
            """SELECT ml.relation,ml.strength,ml.rationale,m.title AS target_title\n               FROM memory_links ml JOIN memories m ON m.id=ml.target_memory_id\n               WHERE ml.source_memory_id=?\n               UNION ALL\n               SELECT ml.relation,ml.strength,ml.rationale,m.title AS target_title\n               FROM memory_links ml JOIN memories m ON m.id=ml.source_memory_id\n               WHERE ml.target_memory_id=? ORDER BY strength DESC LIMIT 20""",
            (memory_id, memory_id),
        )
        source_ids = row["source_ids"] or "[]"
        link_text = f"Sources : {source_ids}\n"
        if links:
            link_text += "\n".join(f"• {item['relation']} → {item['target_title']} ({float(item['strength']):.2f}) — {item['rationale']}" for item in links)
        else:
            link_text += "Aucun lien associatif enregistré."
        set_readonly_text(self.memory_links, link_text)
        self.memory_archive_btn.configure(text="Restaurer" if row["archived"] else "Archiver")

    def open_new_memory_dialog(self):
        window = tk.Toplevel(self.root)
        window.title("Nouveau souvenir explicite")
        window.geometry("580x420")
        window.configure(bg=self.palette.bg)
        outer = ttk.Frame(window, padding=18)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Ce que Luma doit retenir", font=("Segoe UI Semibold", 17)).pack(anchor="w")
        ttk.Label(outer, text="Un souvenir explicite vient directement de toi : il reçoit une forte confiance et n’est pas archivé automatiquement.", style="Subtitle.TLabel", wraplength=530).pack(anchor="w", pady=(3, 14))
        title_var = tk.StringVar()
        ttk.Label(outer, text="Titre").pack(anchor="w")
        ttk.Entry(outer, textvariable=title_var).pack(fill="x", pady=(4, 10))
        ttk.Label(outer, text="Contenu").pack(anchor="w")
        content = tk.Text(outer, height=10, wrap="word", padx=8, pady=8)
        configure_text(content, self.palette)
        content.pack(fill="both", expand=True, pady=(4, 10))
        status = tk.StringVar()
        ttk.Label(outer, textvariable=status, style="Subtitle.TLabel").pack(anchor="w")
        def save():
            title = title_var.get().strip()
            body = content.get("1.0", "end").strip()
            if not title or not body:
                status.set("Titre et contenu sont obligatoires.")
                return
            memory_id = self.core.memory.remember("explicit", title, body, importance=0.95, confidence=0.99, tags=["explicite", "utilisateur"])
            self.selected_memory_id = memory_id
            window.destroy()
            self.refresh_memory()
            self.refresh_dashboard()
            self.toast.show("Souvenir enregistré", "Luma le traitera comme une information explicite venant de toi.", "success")
        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Annuler", command=window.destroy).pack(side="right")
        ttk.Button(buttons, text="Mémoriser", style="Primary.TButton", command=save).pack(side="right", padx=8)

    def save_memory_edit(self):
        if self.selected_memory_id is None:
            return
        title = self.memory_title_entry.get().strip()
        content = self.memory_content.get("1.0", "end").strip()
        if not title or not content:
            self.toast.show("Mémoire", "Le titre et le contenu ne peuvent pas être vides.", "warning")
            return
        if self.core.memory.update_memory(self.selected_memory_id, title, content, confidence=0.99):
            self.refresh_memory()
            self.toast.show("Mémoire corrigée", "Ta correction devient la version de référence à forte confiance.", "success")

    def toggle_memory_archive(self):
        if self.selected_memory_id is None:
            return
        row = self.core.db.one("SELECT archived,memory_type FROM memories WHERE id=?", (self.selected_memory_id,))
        if not row:
            return
        if row["archived"]:
            ok = self.core.memory.restore_memory(self.selected_memory_id)
            message = "Souvenir restauré."
        else:
            ok = self.core.memory.archive_memory(self.selected_memory_id)
            message = "Souvenir archivé sans suppression."
        if ok:
            self.refresh_memory()
            self.refresh_dashboard()
            self.toast.show("Mémoire", message, "success")
        else:
            self.toast.show("Mémoire protégée", "Un souvenir explicite doit être corrigé plutôt qu’archivé.", "warning")

    # ------------------------------------------------------------------
    # Sleep
    # ------------------------------------------------------------------
    def _build_sleep_page(self):
        page = self._new_page("sleep")
        page.grid_rowconfigure(1, weight=1)
        page.grid_columnconfigure(0, weight=1)
        hero = Card(page, self.palette, padx=18, pady=16)
        hero.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        hero.grid_columnconfigure(1, weight=1)
        moon = tk.Canvas(hero, width=105, height=105, bg=self.palette.surface, highlightthickness=0)
        moon.grid(row=0, column=0, rowspan=4, padx=(0, 20))
        moon.create_oval(12, 12, 92, 92, fill=self.palette.accent, outline="")
        moon.create_oval(48, 18, 95, 68, fill=self.palette.surface, outline="")
        moon.create_oval(34, 42, 40, 48, fill=self.palette.text, outline="")
        tk.Label(hero, text="SomniCore", bg=self.palette.surface, fg=self.palette.text, font=("Segoe UI Semibold", 18)).grid(row=0, column=1, sticky="w")
        self.sleep_state_var = tk.StringVar(value="Éveillée")
        tk.Label(hero, textvariable=self.sleep_state_var, bg=self.palette.surface, fg=self.palette.accent, font=("Segoe UI Semibold", 10)).grid(row=1, column=1, sticky="w", pady=(2, 0))
        self.sleep_reason_var = tk.StringVar(value="Évaluation en cours…")
        tk.Label(hero, textvariable=self.sleep_reason_var, bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI", 9), wraplength=650, justify="left").grid(row=2, column=1, sticky="w", pady=(5, 8))
        self.sleep_progress = ttk.Progressbar(hero, mode="indeterminate")
        self.sleep_progress.grid(row=3, column=1, sticky="ew")
        self.sleep_page_btn = ttk.Button(hero, text="Dormir maintenant", style="Primary.TButton", command=self.sleep_now)
        self.sleep_page_btn.grid(row=0, column=2, rowspan=4, padx=(18, 0))

        body = ttk.Frame(page)
        body.grid(row=1, column=0, sticky="nsew")
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=2)
        history_card = Card(body, self.palette, padx=14, pady=13)
        history_card.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        tk.Label(history_card, text="Historique des sommeils", bg=self.palette.surface, fg=self.palette.text, font=("Segoe UI Semibold", 12)).pack(anchor="w", pady=(0, 9))
        self.sleep_tree = ttk.Treeview(history_card, columns=("date", "reason", "processed", "created"), show="headings")
        for col, title, width in (("date", "Date", 125), ("reason", "Raison", 250), ("processed", "Traité", 75), ("created", "Créé", 65)):
            self.sleep_tree.heading(col, text=title)
            self.sleep_tree.column(col, width=width, stretch=col == "reason")
        self.sleep_tree.pack(fill="both", expand=True)
        self.sleep_tree.bind("<<TreeviewSelect>>", self._select_sleep)
        detail_card = Card(body, self.palette, padx=16, pady=14)
        detail_card.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        tk.Label(detail_card, text="Compte rendu", bg=self.palette.surface, fg=self.palette.text, font=("Segoe UI Semibold", 12)).pack(anchor="w")
        self.sleep_detail_meta = tk.StringVar(value="Sélectionne une session.")
        tk.Label(detail_card, textvariable=self.sleep_detail_meta, bg=self.palette.surface, fg=self.palette.muted, font=("Segoe UI", 8), wraplength=390, justify="left").pack(anchor="w", pady=(4, 10))
        self.sleep_detail = tk.Text(detail_card, wrap="word", padx=9, pady=9, font=("Segoe UI", 9))
        configure_text(self.sleep_detail, self.palette, readonly=True)
        self.sleep_detail.pack(fill="both", expand=True)

    def refresh_sleep(self):
        pending = self.core.status()["pending"]
        should, reason = self.core.sleep.should_sleep(self.core.observer.idle_seconds() if self.core.cfg.privacy.observe_idle_time else None)
        if self.sleeping:
            self.sleep_state_var.set("Endormie — consolidation en cours")
            self.sleep_reason_var.set("Luma rejoue les événements, fusionne les doublons et distingue les faits des associations exploratoires.")
        else:
            self.sleep_state_var.set("Prête à dormir" if should else "Éveillée")
            self.sleep_reason_var.set(f"{pending} observation(s) en mémoire de travail. État automatique : {reason}.")
        selected = self.selected_sleep_id
        for item in self.sleep_tree.get_children():
            self.sleep_tree.delete(item)
        for row in self.core.sleep_history(80):
            self.sleep_tree.insert("", "end", iid=str(row["id"]), values=(format_time(row["started_at"], long=True), clip(row["reason"], 45), row["observations_processed"], row["memories_created"]))
        if selected and self.sleep_tree.exists(str(selected)):
            self.sleep_tree.selection_set(str(selected))
            self._show_sleep(selected)
        elif self.sleep_tree.get_children():
            first = self.sleep_tree.get_children()[0]
            self.sleep_tree.selection_set(first)
            self._show_sleep(int(first))

    def _select_sleep(self, _event=None):
        selected = self.sleep_tree.selection()
        if selected:
            self._show_sleep(int(selected[0]))

    def _show_sleep(self, sleep_id: int):
        row = self.core.db.one("SELECT * FROM sleep_sessions WHERE id=?", (sleep_id,))
        if not row:
            return
        self.selected_sleep_id = sleep_id
        self.sleep_detail_meta.set(
            f"Session #{sleep_id} · {format_time(row['started_at'], long=True)} · {row['observations_processed']} observation(s) · {row['memories_created']} souvenir(s) créé(s) · {row['memories_archived']} archivé(s)"
        )
        set_readonly_text(self.sleep_detail, row["digest"] or "Session encore en cours ou sans résumé.")

    def sleep_now(self):
        if self.sleeping:
            self.toast.show("Sommeil", "Une consolidation est déjà en cours.", "warning")
            return
        self.sleeping = True
        self.events.put(("sleep_started", None))
        def worker():
            try:
                report = self.core.sleep.run("sommeil demandé depuis l’interface")
                self.events.put(("sleep_done", report))
            except Exception as exc:
                self.events.put(("sleep_error", str(exc)))
        threading.Thread(target=worker, daemon=True, name="luma-sleep").start()

    # ------------------------------------------------------------------
    # Luma Center: presence, feedback, permissions and safeguards
    # ------------------------------------------------------------------
    def _build_center_page(self):
        page = self._new_page("center")
        page.grid_rowconfigure(0, weight=1)
        page.grid_columnconfigure(0, weight=1)
        self.center_tabs = ttk.Notebook(page)
        self.center_tabs.grid(row=0, column=0, sticky="nsew")

        presence_tab = ttk.Frame(self.center_tabs, padding=12)
        permissions_tab = ttk.Frame(self.center_tabs, padding=12)
        safety_tab = ttk.Frame(self.center_tabs, padding=12)
        self.center_tabs.add(presence_tab, text="Présence et interventions")
        self.center_tabs.add(permissions_tab, text="Permissions")
        self.center_tabs.add(safety_tab, text="Sauvegardes et santé")

        presence_tab.grid_columnconfigure(0, weight=1)
        presence_tab.grid_rowconfigure(2, weight=1)
        state_card = Card(presence_tab, self.palette, padx=18, pady=16)
        state_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        state_card.grid_columnconfigure(1, weight=1)
        orb = tk.Canvas(state_card, width=76, height=76, bg=self.palette.surface, highlightthickness=0)
        orb.grid(row=0, column=0, rowspan=3, padx=(0, 16))
        orb.create_oval(5, 5, 71, 71, fill=self.palette.accent, outline="")
        orb.create_oval(26, 16, 60, 50, fill=self.palette.surface, outline="")
        orb.create_oval(18, 28, 24, 34, fill=self.palette.text, outline="")
        self.center_state_var = tk.StringVar(value="Disponible")
        self.center_state_message_var = tk.StringVar(value="Luma calcule son état transparent…")
        ttk.Label(state_card, textvariable=self.center_state_var, style="Surface.TLabel", font=("Segoe UI Semibold", 17)).grid(row=0, column=1, sticky="w")
        ttk.Label(state_card, textvariable=self.center_state_message_var, style="SurfaceMuted.TLabel", wraplength=760, justify="left").grid(row=1, column=1, sticky="w", pady=(3, 9))
        meters = ttk.Frame(state_card, style="Surface.TFrame")
        meters.grid(row=2, column=1, sticky="ew")
        meters.grid_columnconfigure(1, weight=1)
        meters.grid_columnconfigure(3, weight=1)
        ttk.Label(meters, text="Énergie", style="SurfaceMuted.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 7))
        self.center_energy = ttk.Progressbar(meters, maximum=100)
        self.center_energy.grid(row=0, column=1, sticky="ew", padx=(0, 18))
        ttk.Label(meters, text="Attention", style="SurfaceMuted.TLabel").grid(row=0, column=2, sticky="w", padx=(0, 7))
        self.center_attention = ttk.Progressbar(meters, maximum=100)
        self.center_attention.grid(row=0, column=3, sticky="ew")

        privacy_card = Card(presence_tab, self.palette, padx=16, pady=12)
        privacy_card.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        privacy_card.grid_columnconfigure(0, weight=1)
        self.private_mode_var = tk.StringVar(value="Mode privé inactif")
        ttk.Label(privacy_card, text="Mode privé", style="Surface.TLabel", font=("Segoe UI Semibold", 12)).grid(row=0, column=0, sticky="w")
        ttk.Label(privacy_card, textvariable=self.private_mode_var, style="SurfaceMuted.TLabel").grid(row=1, column=0, sticky="w", pady=(2, 0))
        privacy_actions = ttk.Frame(privacy_card, style="Surface.TFrame")
        privacy_actions.grid(row=0, column=1, rowspan=2, sticky="e")
        ttk.Button(privacy_actions, text="30 min", style="Ghost.TButton", command=lambda: self.start_private_mode(30)).pack(side="left", padx=3)
        ttk.Button(privacy_actions, text="1 heure", style="Ghost.TButton", command=lambda: self.start_private_mode(60)).pack(side="left", padx=3)
        ttk.Button(privacy_actions, text="Jusqu’à reprise", style="Ghost.TButton", command=lambda: self.start_private_mode(None)).pack(side="left", padx=3)
        ttk.Button(privacy_actions, text="Reprendre", style="Primary.TButton", command=self.end_private_mode).pack(side="left", padx=(8, 0))

        intervention_card = Card(presence_tab, self.palette, padx=15, pady=13)
        intervention_card.grid(row=2, column=0, sticky="nsew")
        intervention_card.grid_rowconfigure(1, weight=1)
        intervention_card.grid_columnconfigure(0, weight=1)
        intervention_header = ttk.Frame(intervention_card, style="Surface.TFrame")
        intervention_header.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(intervention_header, text="Interventions en attente de ton retour", style="Surface.TLabel", font=("Segoe UI Semibold", 12)).pack(side="left")
        ttk.Label(intervention_header, text="Ton retour adapte seulement la fréquence, jamais les permissions.", style="SurfaceMuted.TLabel").pack(side="right")
        self.center_interventions = ttk.Treeview(intervention_card, columns=("time", "category", "message"), show="headings", height=8)
        for col, title, width in (("time", "Date", 125), ("category", "Type", 110), ("message", "Message", 760)):
            self.center_interventions.heading(col, text=title)
            self.center_interventions.column(col, width=width, stretch=col == "message")
        self.center_interventions.grid(row=1, column=0, sticky="nsew")
        feedback = ttk.Frame(intervention_card, style="Surface.TFrame")
        feedback.grid(row=2, column=0, sticky="e", pady=(9, 0))
        ttk.Button(feedback, text="Utile", style="Primary.TButton", command=lambda: self.feedback_intervention("useful")).pack(side="left", padx=3)
        ttk.Button(feedback, text="Plus tard", style="Ghost.TButton", command=lambda: self.feedback_intervention("later")).pack(side="left", padx=3)
        ttk.Button(feedback, text="Trop fréquent", style="Ghost.TButton", command=lambda: self.feedback_intervention("too_much")).pack(side="left", padx=3)
        ttk.Button(feedback, text="Ignorer", style="Ghost.TButton", command=lambda: self.feedback_intervention("dismissed")).pack(side="left", padx=3)

        permissions_tab.grid_columnconfigure(0, weight=1)
        permissions_tab.grid_rowconfigure(1, weight=1)
        explanation = Card(permissions_tab, self.palette, padx=16, pady=13)
        explanation.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(explanation, text="Aucune autorisation globale implicite", style="Surface.TLabel", font=("Segoe UI Semibold", 13)).pack(anchor="w")
        ttk.Label(explanation, text="Une approbation concerne une action précise, expire automatiquement et doit être consommée une seule fois. Les achats et envois restent désactivés tant qu’aucun exécuteur sûr n’est installé.", style="SurfaceMuted.TLabel", wraplength=900, justify="left").pack(anchor="w", pady=(4, 0))
        permission_body = ttk.Panedwindow(permissions_tab, orient="horizontal")
        permission_body.grid(row=1, column=0, sticky="nsew")
        caps_frame = ttk.Frame(permission_body, padding=8)
        requests_frame = ttk.Frame(permission_body, padding=8)
        permission_body.add(caps_frame, weight=2)
        permission_body.add(requests_frame, weight=3)
        ttk.Label(caps_frame, text="Capacités connues", font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(0, 7))
        self.capabilities_tree = ttk.Treeview(caps_frame, columns=("risk", "enabled", "description"), show="tree headings")
        self.capabilities_tree.heading("#0", text="Capacité")
        self.capabilities_tree.heading("risk", text="Risque")
        self.capabilities_tree.heading("enabled", text="Global")
        self.capabilities_tree.heading("description", text="Portée")
        self.capabilities_tree.column("#0", width=190)
        self.capabilities_tree.column("risk", width=75, stretch=False)
        self.capabilities_tree.column("enabled", width=70, stretch=False)
        self.capabilities_tree.column("description", width=330)
        self.capabilities_tree.pack(fill="both", expand=True)
        ttk.Label(requests_frame, text="Demandes d’action", font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(0, 7))
        self.permission_requests_tree = ttk.Treeview(requests_frame, columns=("date", "capability", "status", "description"), show="headings")
        for col, title, width in (("date", "Date", 120), ("capability", "Capacité", 120), ("status", "État", 85), ("description", "Action exacte", 430)):
            self.permission_requests_tree.heading(col, text=title)
            self.permission_requests_tree.column(col, width=width, stretch=col == "description")
        self.permission_requests_tree.pack(fill="both", expand=True)
        decisions = ttk.Frame(requests_frame)
        decisions.pack(fill="x", pady=(8, 0))
        ttk.Button(decisions, text="Refuser", style="Ghost.TButton", command=lambda: self.decide_permission(False)).pack(side="right", padx=3)
        ttk.Button(decisions, text="Autoriser cette action", style="Primary.TButton", command=lambda: self.decide_permission(True)).pack(side="right", padx=3)

        safety_tab.grid_columnconfigure(0, weight=1)
        safety_tab.grid_rowconfigure(1, weight=1)
        health_card = Card(safety_tab, self.palette, padx=16, pady=13)
        health_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        health_card.grid_columnconfigure(0, weight=1)
        ttk.Label(health_card, text="État du système", style="Surface.TLabel", font=("Segoe UI Semibold", 13)).grid(row=0, column=0, sticky="w")
        self.health_var = tk.StringVar(value="Diagnostic en cours…")
        ttk.Label(health_card, textvariable=self.health_var, style="SurfaceMuted.TLabel", wraplength=850, justify="left").grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Button(health_card, text="Actualiser le diagnostic", style="Ghost.TButton", command=self.refresh_center).grid(row=0, column=1, rowspan=2, sticky="e")

        backup_card = Card(safety_tab, self.palette, padx=15, pady=13)
        backup_card.grid(row=1, column=0, sticky="nsew")
        backup_card.grid_rowconfigure(1, weight=1)
        backup_card.grid_columnconfigure(0, weight=1)
        backup_header = ttk.Frame(backup_card, style="Surface.TFrame")
        backup_header.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(backup_header, text="Sauvegardes locales vérifiées", style="Surface.TLabel", font=("Segoe UI Semibold", 12)).pack(side="left")
        self.backup_include_secrets_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(backup_header, text="Inclure le coffre de clés (déconseillé)", variable=self.backup_include_secrets_var).pack(side="right")
        self.backup_paths: dict[str, str] = {}
        self.backup_tree = ttk.Treeview(backup_card, columns=("date", "size", "secrets", "health", "file"), show="headings")
        for col, title, width in (("date", "Créée", 160), ("size", "Taille", 80), ("secrets", "Clés", 65), ("health", "Base", 80), ("file", "Fichier", 520)):
            self.backup_tree.heading(col, text=title)
            self.backup_tree.column(col, width=width, stretch=col == "file")
        self.backup_tree.grid(row=1, column=0, sticky="nsew")
        backup_actions = ttk.Frame(backup_card, style="Surface.TFrame")
        backup_actions.grid(row=2, column=0, sticky="ew", pady=(9, 0))
        ttk.Button(backup_actions, text="Créer une sauvegarde", style="Primary.TButton", command=self.create_backup).pack(side="left", padx=3)
        ttk.Button(backup_actions, text="Vérifier", style="Ghost.TButton", command=self.verify_backup).pack(side="left", padx=3)
        ttk.Button(backup_actions, text="Restaurer au redémarrage", style="Ghost.TButton", command=self.schedule_restore).pack(side="left", padx=3)
        ttk.Button(backup_actions, text="Ouvrir le dossier", style="Ghost.TButton", command=self.open_backup_folder).pack(side="right", padx=3)

    def refresh_center(self):
        if not hasattr(self, "center_state_var"):
            return
        state = self.core.presence_snapshot(self.sleeping)
        self.center_state_var.set(state["label"])
        self.center_state_message_var.set(state["message"])
        self.center_energy.configure(value=round(state["energy"] * 100))
        self.center_attention.configure(value=round(state["attention"] * 100))
        private_until = self.core.private_until()
        if private_until:
            self.private_mode_var.set(f"Actif jusqu’au {format_time(private_until, long=True)}. Les sources autorisées ne sont plus observées.")
        elif self.core.cfg.privacy.paused:
            self.private_mode_var.set("Observation suspendue jusqu’à une reprise manuelle.")
        else:
            self.private_mode_var.set("Inactif — seules les sources explicitement autorisées peuvent être observées.")

        for item in self.center_interventions.get_children():
            self.center_interventions.delete(item)
        for row in self.core.pending_interventions(100):
            self.center_interventions.insert("", "end", iid=str(row["id"]), values=(format_time(row["created_at"], long=True), row["category"], clip(row["message"], 190)))

        for item in self.capabilities_tree.get_children():
            self.capabilities_tree.delete(item)
        for cap in self.core.permissions.capabilities():
            self.capabilities_tree.insert("", "end", iid=cap["key"], text=cap["label"], values=(cap["risk"], "oui" if cap["globally_enabled"] else "non", cap["description"]))
        for item in self.permission_requests_tree.get_children():
            self.permission_requests_tree.delete(item)
        for row in self.core.permissions.history(200):
            self.permission_requests_tree.insert("", "end", iid=str(row["id"]), values=(format_time(row["created_at"], long=True), row["capability"], row["status"], clip(row["description"], 140)))

        health = self.core.health_report()
        provider_text = ", ".join(health["providers"]) or "aucun"
        parts = [
            f"SQLite {'OK' if health['database_ok'] else 'ERREUR'} ({health['database_detail']})",
            f"configuration {'présente' if health['config_exists'] else 'absente'}",
            f"fournisseurs: {provider_text}",
            f"{health['failed_calls_24h']} échec(s) IA sur 24 h",
            f"{health['pending_permissions']} permission(s) en attente",
            f"{health['backup_count']} sauvegarde(s)",
        ]
        if health.get("last_restore"):
            parts.append(str(health["last_restore"]))
        if health.get("last_backup_error"):
            parts.append("Dernière erreur de sauvegarde: " + str(health["last_backup_error"]))
        self.health_var.set(" · ".join(parts))

        for item in self.backup_tree.get_children():
            self.backup_tree.delete(item)
        self.backup_paths.clear()
        for index, info in enumerate(self.core.backups.list()):
            iid = f"b{index}"
            self.backup_paths[iid] = info.path
            size = f"{info.size_bytes / 1024 / 1024:.2f} Mo"
            self.backup_tree.insert("", "end", iid=iid, values=(format_time(info.created_at, long=True), size, "oui" if info.includes_secrets else "non", "OK" if info.database_ok else "?", Path(info.path).name))

    def start_private_mode(self, minutes: int | None):
        until = self.core.start_private_mode(minutes)
        message = "Observation suspendue jusqu’à une reprise manuelle." if until is None else f"Observation suspendue jusqu’au {format_time(until, long=True)}."
        self.toast.show("Mode privé", message, "warning")
        self._update_status()
        self.refresh_center()

    def end_private_mode(self):
        self.core.end_private_mode()
        self.toast.show("Mode privé", "Les sources autorisées peuvent de nouveau être observées.", "success")
        self._update_status()
        self.refresh_center()

    def feedback_intervention(self, response: str):
        selection = self.center_interventions.selection()
        if not selection:
            self.toast.show("Intervention", "Sélectionne d’abord un message.", "warning")
            return
        if self.core.intervention_feedback(int(selection[0]), response):
            labels = {"useful": "Retour utile enregistré.", "later": "Luma attendra davantage.", "too_much": "La fréquence sera réduite.", "dismissed": "Message classé sans apprentissage fort."}
            self.toast.show("Intervention", labels[response], "success")
            self.refresh_center()
        else:
            self.toast.show("Intervention", "Ce retour a déjà été enregistré.", "warning")

    def decide_permission(self, approved: bool):
        selection = self.permission_requests_tree.selection()
        if not selection:
            self.toast.show("Permission", "Sélectionne une demande en attente.", "warning")
            return
        request_id = int(selection[0])
        if approved:
            row = self.core.db.one("SELECT description,capability FROM action_requests WHERE id=?", (request_id,))
            if row is None or not messagebox.askyesno("Autoriser une action unique", f"Autoriser uniquement cette action ?\n\n{row['description']}\n\nCapacité : {row['capability']}\nCette autorisation expirera et ne donne aucun droit global.", parent=self.root):
                return
        ok = self.core.permissions.decide(request_id, approved)
        self.toast.show("Permission", "Action autorisée une fois." if approved and ok else "Action refusée." if ok else "Demande déjà traitée.", "success" if ok else "warning")
        self.refresh_center()

    def create_backup(self):
        include_secrets = bool(self.backup_include_secrets_var.get())
        if include_secrets and not messagebox.askyesno("Inclure les clés API", "Cette sauvegarde contiendra le coffre local de clés. Elle doit être protégée comme un mot de passe. Continuer ?", parent=self.root):
            return
        self.toast.show("Sauvegarde", "Création et vérification de la copie…", "info")
        def worker():
            try:
                info = self.core.backups.create("manuel", include_secrets=include_secrets)
                self.events.put(("backup_done", info))
            except Exception as exc:
                self.events.put(("backup_error", str(exc)))
        threading.Thread(target=worker, daemon=True, name="luma-backup").start()

    def _selected_backup_path(self) -> str | None:
        selection = self.backup_tree.selection()
        if not selection:
            self.toast.show("Sauvegarde", "Sélectionne une sauvegarde.", "warning")
            return None
        return self.backup_paths.get(selection[0])

    def verify_backup(self):
        path = self._selected_backup_path()
        if not path:
            return
        try:
            info = self.core.backups.inspect(path, deep=True)
            self.toast.show("Sauvegarde vérifiée", f"Base {'saine' if info.database_ok else 'invalide'} · {Path(path).name}", "success" if info.database_ok else "error")
        except Exception as exc:
            self.toast.show("Sauvegarde invalide", str(exc), "error")

    def schedule_restore(self):
        path = self._selected_backup_path()
        if not path:
            return
        if not messagebox.askyesno("Restaurer la mémoire", "La mémoire actuelle sera remplacée au prochain lancement. Une copie pré-restauration sera conservée automatiquement. Continuer ?", parent=self.root):
            return
        try:
            info = self.core.backups.schedule_restore(path)
        except Exception as exc:
            self.toast.show("Restauration impossible", str(exc), "error")
            return
        restart = messagebox.askyesno("Restauration planifiée", f"La sauvegarde du {format_time(info.created_at, long=True)} est vérifiée.\n\nRedémarrer Luma maintenant pour appliquer la restauration ?", parent=self.root)
        if restart:
            self._restart_application()
        else:
            self.toast.show("Restauration", "Elle sera appliquée au prochain lancement.", "warning")

    def _restart_application(self):
        try:
            import subprocess
            import sys
            root_dir = Path(self.core.config_path).resolve().parent
            script = root_dir / "run_gui.py"
            env = os.environ.copy()
            env["LUMA_RESTART_DELAY"] = "1.2"
            subprocess.Popen([sys.executable, str(script)], cwd=root_dir, env=env)
            self.close()
        except OSError as exc:
            self.toast.show("Redémarrage impossible", str(exc), "error")

    def open_backup_folder(self):
        folder = self.core.backups.backup_dir
        folder.mkdir(parents=True, exist_ok=True)
        try:
            if os.name == "nt":
                os.startfile(folder)  # type: ignore[attr-defined]
            elif os.uname().sysname == "Darwin":
                import subprocess
                subprocess.Popen(["open", str(folder)])
            else:
                import subprocess
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception as exc:
            self.toast.show("Dossier de sauvegarde", str(folder), "info")

    # ------------------------------------------------------------------
    # Activity
    # ------------------------------------------------------------------
    def _build_activity_page(self):
        page = self._new_page("activity")
        page.grid_rowconfigure(1, weight=1)
        page.grid_columnconfigure(0, weight=1)
        bar = ttk.Frame(page)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.activity_privacy_var = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.activity_privacy_var, style="Subtitle.TLabel").pack(side="left")
        ttk.Button(bar, text="Exporter un rapport", style="Ghost.TButton", command=self.export_activity_report).pack(side="right")
        ttk.Button(bar, text="Actualiser", style="Ghost.TButton", command=self.refresh_activity).pack(side="right", padx=8)
        self.activity_tabs = ttk.Notebook(page)
        self.activity_tabs.grid(row=1, column=0, sticky="nsew")
        observations_tab = ttk.Frame(self.activity_tabs, padding=10)
        interventions_tab = ttk.Frame(self.activity_tabs, padding=10)
        api_tab = ttk.Frame(self.activity_tabs, padding=10)
        self.activity_tabs.add(observations_tab, text="Observations")
        self.activity_tabs.add(interventions_tab, text="Interventions")
        self.activity_tabs.add(api_tab, text="Appels IA")
        self.observations_tree = ttk.Treeview(observations_tab, columns=("date", "kind", "source", "content", "state"), show="headings")
        for col, title, width in (("date", "Date", 125), ("kind", "Type", 110), ("source", "Source", 120), ("content", "Contenu filtré", 580), ("state", "Mémoire", 90)):
            self.observations_tree.heading(col, text=title)
            self.observations_tree.column(col, width=width, stretch=col == "content")
        self.observations_tree.pack(fill="both", expand=True)
        self.interventions_tree = ttk.Treeview(interventions_tab, columns=("date", "category", "score", "delivered", "message"), show="headings")
        for col, title, width in (("date", "Date", 125), ("category", "Type", 110), ("score", "Score", 70), ("delivered", "Affichée", 75), ("message", "Message", 650)):
            self.interventions_tree.heading(col, text=title)
            self.interventions_tree.column(col, width=width, stretch=col == "message")
        self.interventions_tree.pack(fill="both", expand=True)
        self.api_tree = ttk.Treeview(api_tab, columns=("date", "purpose", "provider", "model", "latency", "status", "error"), show="headings")
        for col, title, width in (("date", "Date", 125), ("purpose", "Usage", 100), ("provider", "Fournisseur", 105), ("model", "Modèle", 180), ("latency", "Latence", 75), ("status", "État", 70), ("error", "Erreur", 390)):
            self.api_tree.heading(col, text=title)
            self.api_tree.column(col, width=width, stretch=col == "error")
        self.api_tree.pack(fill="both", expand=True)

    def refresh_activity(self):
        paused = self.core.cfg.privacy.paused
        watched = len(self.core.cfg.privacy.watch_directories)
        self.activity_privacy_var.set(f"Observation {'en pause' if paused else 'active'} · fenêtre {'oui' if self.core.cfg.privacy.observe_active_window else 'non'} · {watched} dossier(s) autorisé(s) · lecture du contenu {'oui' if self.core.cfg.privacy.read_file_contents else 'non'}")
        for tree in (self.observations_tree, self.interventions_tree, self.api_tree):
            for item in tree.get_children():
                tree.delete(item)
        rows = self.core.db.query("SELECT * FROM observations ORDER BY id DESC LIMIT 500")
        for row in rows:
            self.observations_tree.insert("", "end", values=(format_time(row["created_at"], long=True), row["kind"], clip(row["source"], 24), clip(row["payload"], 130), "consolidé" if row["consolidated"] else "en attente"))
        for row in self.core.db.query("SELECT * FROM interventions ORDER BY id DESC LIMIT 300"):
            self.interventions_tree.insert("", "end", values=(format_time(row["created_at"], long=True), row["category"], f"{float(row['score']):.2f}", "oui" if row["delivered"] else "non", clip(row["message"], 150)))
        for row in self.core.llm_history(300):
            self.api_tree.insert("", "end", values=(format_time(row["created_at"], long=True), row["purpose"], row["provider"], row["model"], f"{row['latency_ms']} ms", "OK" if row["success"] else "échec", clip(row.get("error"), 110)))

    def export_activity_report(self):
        path = filedialog.asksaveasfilename(parent=self.root, title="Exporter le rapport Luma", defaultextension=".txt", filetypes=[("Fichier texte", "*.txt")], initialfile="rapport_luma.txt")
        if not path:
            return
        snap = self.core.dashboard_snapshot()
        lines = [
            f"RAPPORT LUMA — {datetime.now().strftime('%d/%m/%Y %H:%M')}",
            "",
            f"Fournisseur : {snap['provider']} / {snap['model']}",
            f"Souvenirs actifs : {snap['memories']} | archivés : {snap['archived']}",
            f"Projets actifs : {snap['projects']} | en attente : {snap['waiting_projects']}",
            f"Observations à consolider : {snap['pending']}",
            "",
            "ACTIVITÉ RÉCENTE",
        ]
        for row in self.core.recent_activity(100):
            lines.append(f"{format_time(row['created_at'], long=True)} | {row['category']}/{row['subtype']} | {row['source']} | {row['content']}")
        Path(path).write_text("\n".join(lines), encoding="utf-8")
        self.toast.show("Rapport exporté", path, "success")

    # ------------------------------------------------------------------
    # Settings and global refresh
    # ------------------------------------------------------------------
    def _build_settings_page(self):
        page = self._new_page("settings")
        page.grid_rowconfigure(0, weight=1)
        page.grid_columnconfigure(0, weight=1)
        self.settings_panel = SettingsPanel(page, self, self.palette, self._settings_saved)
        self.settings_panel.grid(row=0, column=0, sticky="nsew")

    def _settings_saved(self, theme_changed: bool):
        self.brand_name_var.set(self.core.cfg.agent.name)
        self.root.title(f"{self.core.cfg.agent.name} — compagnon IA")
        if theme_changed:
            self._build_shell()
            self.show_page("settings")
        else:
            self._update_status()
            self.refresh_page("settings")
        self._restart_tray()
        self.toast.show("Réglages", "Les changements sont appliqués.", "success")

    def refresh_page(self, page: str | None = None):
        page = page or self.current_page
        try:
            if page == "dashboard":
                self.refresh_dashboard()
            elif page == "chat":
                self.refresh_chat()
            elif page == "projects":
                self.refresh_projects()
            elif page == "memory":
                self.refresh_memory()
            elif page == "sleep":
                self.refresh_sleep()
            elif page == "center":
                self.refresh_center()
            elif page == "activity":
                self.refresh_activity()
            elif page == "settings":
                self.settings_panel.load_values()
        except Exception as exc:
            self.toast.show("Actualisation impossible", str(exc), "error")

    def _update_status(self):
        status = self.core.status()
        paused = status["observation_paused"]
        if self.sleeping:
            state = "Sommeil en cours"
            color = self.palette.warning
        elif status.get("private_until"):
            state = "Mode privé"
            color = self.palette.warning
        elif paused:
            state = "Observation en pause"
            color = self.palette.warning
        else:
            state = "En fonctionnement"
            color = self.palette.success
        self.sidebar_status_var.set(state)
        self.sidebar_dot.itemconfigure(self.sidebar_dot_id, fill=color)
        self.sidebar_provider_var.set(f"{status['provider']} / {status['model']}")
        attention = status.get("pending_permissions", 0) + status.get("pending_interventions", 0)
        suffix = f" · {attention} à valider" if attention else ""
        self.top_status_var.set(f"{status['memories']} souvenirs · {status['projects']} projets · {status['pending']} à consolider{suffix}")
        self.pause_btn.configure(text="Reprendre" if paused else "Pause")
        self.sleep_btn.configure(state="disabled" if self.sleeping else "normal", text="Sommeil…" if self.sleeping else "☾ Dormir")
        if hasattr(self, "sleep_page_btn"):
            self.sleep_page_btn.configure(state="disabled" if self.sleeping else "normal", text="Sommeil en cours…" if self.sleeping else "Dormir maintenant")

    # ------------------------------------------------------------------
    # Background loop and event queue
    # ------------------------------------------------------------------
    def _agent_loop(self):
        while not self.stop_event.is_set():
            try:
                for message in self.core.run_once():
                    self.events.put(("agent", message))
            except Exception as exc:
                self.events.put(("error", str(exc)))
            self.stop_event.wait(max(1, self.core.cfg.agent.tick_seconds))

    def _poll(self):
        try:
            while True:
                kind, payload = self.events.get_nowait()
                self._handle_event(kind, payload)
        except queue.Empty:
            pass
        self._update_status()
        now = time.monotonic()
        if now - self.last_periodic_refresh >= 5:
            self.last_periodic_refresh = now
            if self.current_page in {"dashboard", "sleep", "center"}:
                self.refresh_page(self.current_page)
        if not self.stop_event.is_set():
            self.root.after(300, self._poll)

    def _handle_event(self, kind: str, payload: object):
        if kind == "reply":
            self.replying = False
            self.send_btn.configure(state="normal", text="Envoyer")
            self.chat_hint_var.set("Entrée pour envoyer · Maj+Entrée pour une nouvelle ligne")
            last = self.core.db.one("SELECT * FROM conversations WHERE role='assistant' ORDER BY id DESC LIMIT 1")
            if last:
                self._append_chat("assistant", str(payload), last["created_at"], last["provider"], last["model"])
            else:
                self._append_chat("assistant", str(payload))
            self.refresh_dashboard()
            self.refresh_memory()
        elif kind == "reply_error":
            self.replying = False
            self.send_btn.configure(state="normal", text="Envoyer")
            self.chat_hint_var.set("La réponse a échoué. Ton message reste enregistré visuellement.")
            self._append_chat("system", f"Erreur de réponse : {payload}")
            self.toast.show("Réponse impossible", str(payload), "error")
        elif kind == "agent":
            self._append_chat("assistant", str(payload))
            self.toast.show(self.core.cfg.agent.name, clip(payload, 190), "info")
            self.refresh_dashboard()
            if self.current_page == "projects":
                self.refresh_projects()
        elif kind == "sleep_started":
            self.sleeping = True
            self.sleep_progress.start(12)
            self.sleep_state_var.set("Endormie — consolidation en cours")
            self.sleep_page_btn.configure(state="disabled")
            self.sleep_btn.configure(state="disabled")
        elif kind == "sleep_done":
            self.sleeping = False
            self.sleep_progress.stop()
            report = payload
            self._append_chat("assistant", f"Je suis réveillée. {report.digest}")
            self.toast.show("Sommeil terminé", f"{report.processed} observations, {report.created} nouveaux souvenirs.", "success")
            self.refresh_sleep()
            self.refresh_dashboard()
            self.refresh_memory()
        elif kind == "sleep_error":
            self.sleeping = False
            self.sleep_progress.stop()
            self.toast.show("Sommeil interrompu", str(payload), "error")
        elif kind == "tray_show":
            self.show_window()
        elif kind == "tray_sleep":
            self.sleep_now()
        elif kind == "tray_pause":
            self.toggle_pause()
        elif kind == "tray_quit":
            self.request_quit()
        elif kind == "backup_done":
            info = payload
            self.toast.show("Sauvegarde terminée", f"{Path(info.path).name} · base vérifiée", "success")
            self.refresh_center()
            self.refresh_dashboard()
        elif kind == "backup_error":
            self.toast.show("Sauvegarde impossible", str(payload), "error")
        elif kind == "error":
            self.sidebar_status_var.set("Erreur interne")
            self.toast.show("Erreur interne", clip(payload, 220), "error")

    # ------------------------------------------------------------------
    # Global actions, tray and lifecycle
    # ------------------------------------------------------------------
    def toggle_pause(self):
        paused = self.core.toggle_observation()
        self._update_status()
        if hasattr(self, "settings_panel"):
            self.settings_panel.paused_var.set(paused)
        self.toast.show("Observation", "Luma n’observe plus les sources autorisées." if paused else "Observation autorisée reprise.", "warning" if paused else "success")
        return paused

    def _start_tray(self):
        if not self.core.cfg.ui.show_tray_icon or self.tray is not None:
            return
        self.tray = TrayController(
            self.core.cfg.agent.name,
            lambda: self.events.put(("tray_show", None)),
            lambda: self.events.put(("tray_sleep", None)),
            lambda: self.events.put(("tray_pause", None)),
            lambda: self.events.put(("tray_quit", None)),
        )
        if not self.tray.start():
            self.tray = None

    def _restart_tray(self):
        if self.tray is not None:
            self.tray.stop()
            self.tray = None
        self.root.after(300, self._start_tray)

    def show_window(self):
        self.root.deiconify()
        self.root.lift()
        try:
            self.root.attributes("-topmost", True)
            self.root.after(180, lambda: self.root.attributes("-topmost", False))
        except tk.TclError:
            pass
        if self.current_page == "chat":
            self.chat_input.focus_set()

    def on_window_close(self):
        if self.core.cfg.ui.keep_running_on_close:
            if self.tray and self.tray.available:
                self.root.withdraw()
                message = "Luma continue dans la zone de notification."
            else:
                self.root.iconify()
                message = "Luma continue dans la barre des tâches."
            self.core.notifier.send(self.core.cfg.agent.name, message)
        else:
            self.request_quit()

    def request_quit(self):
        if self.core.cfg.ui.confirm_quit:
            answer = messagebox.askyesno(
                "Quitter Luma",
                "Quitter réellement Luma ?\n\nLa mémoire reste enregistrée, mais l’observation, les projets et le sommeil automatique s’arrêtent jusqu’au prochain lancement.",
                parent=self.root,
            )
            if not answer:
                return
        self.close()

    def close(self):
        self.stop_event.set()
        if self.tray is not None:
            self.tray.stop()
        try:
            self.core.close()
        except Exception:
            pass
        if self.single_instance is not None:
            try:
                self.single_instance.close()
            except Exception:
                pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main():
    root = tk.Tk()
    LumaGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
