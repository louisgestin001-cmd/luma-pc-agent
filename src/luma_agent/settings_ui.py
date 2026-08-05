from __future__ import annotations

from pathlib import Path
import os
import subprocess
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk
from typing import Callable

from .config import save_config
from .llm import LLMError, build_llm, list_provider_models
from .setup_wizard import ID_TO_LABEL, KEY_URLS, LABEL_TO_ID, MODEL_ATTR, PROVIDERS
from .ui_theme import Palette


class SettingsPanel(ttk.Frame):
    def __init__(self, master, app, palette: Palette, on_saved: Callable[[bool], None]):
        super().__init__(master)
        self.app = app
        self.core = app.core
        self.palette = palette
        self.on_saved = on_saved
        self.cfg = self.core.cfg
        self.status_var = tk.StringVar(value="Les changements sont appliqués lorsque tu cliques sur Enregistrer.")
        self._build()
        self.load_values()

    def _build(self):
        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 12))
        left = ttk.Frame(header)
        left.pack(side="left", fill="x", expand=True)
        ttk.Label(left, text="Réglages", style="Title.TLabel").pack(anchor="w")
        ttk.Label(left, text="Modèle, vie privée, autonomie et apparence — au même endroit.", style="Subtitle.TLabel").pack(anchor="w", pady=(2, 0))
        ttk.Button(header, text="Enregistrer", style="Primary.TButton", command=self.save).pack(side="right")

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True)
        self.identity_tab = ttk.Frame(self.notebook, padding=18)
        self.ai_tab = ttk.Frame(self.notebook, padding=18)
        self.privacy_tab = ttk.Frame(self.notebook, padding=18)
        self.autonomy_tab = ttk.Frame(self.notebook, padding=18)
        self.interface_tab = ttk.Frame(self.notebook, padding=18)
        self.notebook.add(self.identity_tab, text="Identité")
        self.notebook.add(self.ai_tab, text="Intelligence")
        self.notebook.add(self.privacy_tab, text="Vie privée")
        self.notebook.add(self.autonomy_tab, text="Autonomie")
        self.notebook.add(self.interface_tab, text="Interface")

        self._build_identity()
        self._build_ai()
        self._build_privacy()
        self._build_autonomy()
        self._build_interface()

        status_bar = ttk.Frame(self, style="Surface.TFrame", padding=(12, 8))
        status_bar.pack(fill="x", pady=(10, 0))
        ttk.Label(status_bar, textvariable=self.status_var, style="SurfaceMuted.TLabel", wraplength=820).pack(side="left", fill="x", expand=True)
        ttk.Button(status_bar, text="Ouvrir le diagnostic", style="Ghost.TButton", command=self.open_diagnostic).pack(side="right")

    def _section_title(self, parent, title: str, detail: str):
        ttk.Label(parent, text=title, font=("Segoe UI Semibold", 14)).pack(anchor="w")
        ttk.Label(parent, text=detail, style="Subtitle.TLabel", wraplength=760).pack(anchor="w", pady=(2, 14))

    def _form_row(self, parent, row: int, label: str, widget, detail: str = ""):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="nw", pady=8, padx=(0, 20))
        widget.grid(row=row, column=1, sticky="ew", pady=8)
        if detail:
            ttk.Label(parent, text=detail, style="Subtitle.TLabel", wraplength=520).grid(row=row + 1, column=1, sticky="w", pady=(0, 7))
        parent.columnconfigure(1, weight=1)

    def _build_identity(self):
        self._section_title(self.identity_tab, "Identité et rythme", "Définis comment Luma se présente et quand elle peut t’interrompre.")
        form = ttk.Frame(self.identity_tab)
        form.pack(fill="x")
        self.name_var = tk.StringVar()
        self.owner_var = tk.StringVar()
        self.personality_var = tk.StringVar()
        self.cooldown_var = tk.IntVar()
        self.quiet_start_var = tk.IntVar()
        self.quiet_end_var = tk.IntVar()
        self.start_min_var = tk.BooleanVar()
        self.adaptive_interventions_var = tk.BooleanVar()
        self._form_row(form, 0, "Nom de l’IA", ttk.Entry(form, textvariable=self.name_var))
        self._form_row(form, 1, "Ton prénom", ttk.Entry(form, textvariable=self.owner_var))
        self._form_row(form, 2, "Personnalité", ttk.Entry(form, textvariable=self.personality_var), "Une description courte, par exemple : curieuse, directe, chaleureuse et honnête.")
        timing = ttk.Frame(form)
        ttk.Label(timing, text="Silence de").pack(side="left")
        ttk.Spinbox(timing, from_=0, to=23, width=5, textvariable=self.quiet_start_var).pack(side="left", padx=6)
        ttk.Label(timing, text="h à").pack(side="left")
        ttk.Spinbox(timing, from_=0, to=23, width=5, textvariable=self.quiet_end_var).pack(side="left", padx=6)
        ttk.Label(timing, text="h").pack(side="left")
        self._form_row(form, 4, "Heures silencieuses", timing)
        cooldown = ttk.Frame(form)
        ttk.Spinbox(cooldown, from_=5, to=720, increment=5, width=8, textvariable=self.cooldown_var).pack(side="left")
        ttk.Label(cooldown, text="minutes minimum entre deux interventions").pack(side="left", padx=8)
        self._form_row(form, 5, "Fréquence", cooldown)
        ttk.Checkbutton(self.identity_tab, text="Adapter progressivement la fréquence selon mes retours", variable=self.adaptive_interventions_var).pack(anchor="w", pady=(14, 4))
        ttk.Checkbutton(self.identity_tab, text="Démarrer Luma minimisée", variable=self.start_min_var).pack(anchor="w", pady=4)

    def _build_ai(self):
        self._section_title(self.ai_tab, "Cerveau de Luma", "Utilise Ollama gratuitement en local, une API cloud, ou un secours automatique entre plusieurs fournisseurs.")
        form = ttk.Frame(self.ai_tab)
        form.pack(fill="x")
        self.auto_var = tk.BooleanVar()
        self.provider_var = tk.StringVar()
        self.model_var = tk.StringVar()
        self.api_key_var = tk.StringVar()
        self.base_url_var = tk.StringVar()
        self.cloud_background_var = tk.BooleanVar()
        self.temperature_var = tk.DoubleVar()
        self.max_tokens_var = tk.IntVar()

        provider_combo = ttk.Combobox(form, textvariable=self.provider_var, values=[label for _, label in PROVIDERS], state="readonly")
        provider_combo.bind("<<ComboboxSelected>>", self._provider_changed)
        self._form_row(form, 0, "Fournisseur principal", provider_combo)

        model_tools = ttk.Frame(form)
        self.model_combo = ttk.Combobox(model_tools, textvariable=self.model_var)
        self.model_combo.pack(side="left", fill="x", expand=True)
        ttk.Button(model_tools, text="Détecter", command=self.detect_models).pack(side="right", padx=(8, 0))
        self._form_row(form, 1, "Modèle", model_tools)

        key_tools = ttk.Frame(form)
        self.key_entry = ttk.Entry(key_tools, textvariable=self.api_key_var, show="•")
        self.key_entry.pack(side="left", fill="x", expand=True)
        self.key_status = ttk.Label(key_tools, text="", style="Subtitle.TLabel")
        self.key_status.pack(side="left", padx=8)
        self.create_key_btn = ttk.Button(key_tools, text="Créer une clé", command=self.open_key_page)
        self.create_key_btn.pack(side="right")
        self._form_row(form, 2, "Clé API", key_tools, "Laisse le champ vide pour conserver la clé déjà protégée sur ce PC.")

        self.base_url_entry = ttk.Entry(form, textvariable=self.base_url_var)
        self.base_url_label = ttk.Label(form, text="URL compatible OpenAI")
        self.base_url_label.grid(row=4, column=0, sticky="w", pady=8, padx=(0, 20))
        self.base_url_entry.grid(row=4, column=1, sticky="ew", pady=8)

        sampling = ttk.Frame(form)
        ttk.Label(sampling, text="Température").pack(side="left")
        ttk.Spinbox(sampling, from_=0, to=2, increment=0.1, width=6, textvariable=self.temperature_var).pack(side="left", padx=(6, 18))
        ttk.Label(sampling, text="Réponse max.").pack(side="left")
        ttk.Spinbox(sampling, from_=128, to=8192, increment=128, width=8, textvariable=self.max_tokens_var).pack(side="left", padx=6)
        ttk.Label(sampling, text="tokens").pack(side="left")
        self._form_row(form, 5, "Génération", sampling)

        ttk.Checkbutton(self.ai_tab, text="Choisir automatiquement un fournisseur de secours", variable=self.auto_var).pack(anchor="w", pady=(15, 4))
        ttk.Checkbutton(self.ai_tab, text="Autoriser les API cloud pendant le sommeil et les projets en arrière-plan", variable=self.cloud_background_var).pack(anchor="w", pady=4)
        ttk.Label(self.ai_tab, text="Cette seconde option peut consommer du crédit sans message direct. Elle reste désactivée par défaut.", style="Subtitle.TLabel").pack(anchor="w", padx=(22, 0))
        tools = ttk.Frame(self.ai_tab)
        tools.pack(fill="x", pady=(16, 0))
        ttk.Button(tools, text="Tester la connexion", style="Primary.TButton", command=self.test_provider).pack(side="left")
        ttk.Button(tools, text="Gérer toutes les clés", command=self.open_key_manager).pack(side="left", padx=8)

    def _build_privacy(self):
        self._section_title(self.privacy_tab, "Ce que Luma peut observer", "Tout est explicite et peut être coupé immédiatement. Luma ne possède ni keylogger, ni capture d’écran permanente.")
        self.observe_window_var = tk.BooleanVar()
        self.observe_idle_var = tk.BooleanVar()
        self.read_contents_var = tk.BooleanVar()
        self.paused_var = tk.BooleanVar()
        self.watch_dir_var = tk.StringVar()
        ttk.Checkbutton(self.privacy_tab, text="Observer le titre de la fenêtre active", variable=self.observe_window_var).pack(anchor="w", pady=5)
        ttk.Checkbutton(self.privacy_tab, text="Observer le temps d’inactivité pour choisir quand dormir", variable=self.observe_idle_var).pack(anchor="w", pady=5)
        ttk.Checkbutton(self.privacy_tab, text="Lire de courts extraits des fichiers texte autorisés", variable=self.read_contents_var).pack(anchor="w", pady=5)
        ttk.Checkbutton(self.privacy_tab, text="Mettre toute l’observation en pause", variable=self.paused_var).pack(anchor="w", pady=5)
        folder = ttk.Frame(self.privacy_tab)
        folder.pack(fill="x", pady=(16, 5))
        ttk.Entry(folder, textvariable=self.watch_dir_var).pack(side="left", fill="x", expand=True)
        ttk.Button(folder, text="Choisir un dossier", command=self.choose_folder).pack(side="right", padx=(8, 0))
        ttk.Label(self.privacy_tab, text="Un seul dossier principal est affiché ici. Les fichiers secrets connus, .env, gestionnaires de mots de passe et dossiers techniques sont filtrés.", style="Subtitle.TLabel", wraplength=760).pack(anchor="w")

    def _build_autonomy(self):
        self._section_title(self.autonomy_tab, "Autonomie bornée", "Luma peut préparer et analyser. Les actions externes ou risquées restent soumises à ton autorisation.")
        self.allow_projects_var = tk.BooleanVar()
        self.require_confirmation_var = tk.BooleanVar()
        self.max_projects_var = tk.IntVar()
        self.min_mentions_var = tk.IntVar()
        self.max_steps_var = tk.IntVar()
        self.permission_timeout_var = tk.IntVar()
        self.backup_hours_var = tk.IntVar()
        self.backup_keep_var = tk.IntVar()
        ttk.Checkbutton(self.autonomy_tab, text="Autoriser Luma à proposer de nouveaux projets", variable=self.allow_projects_var).pack(anchor="w", pady=5)
        ttk.Checkbutton(self.autonomy_tab, text="Toujours demander avant une action externe", variable=self.require_confirmation_var).pack(anchor="w", pady=5)
        grid = ttk.Frame(self.autonomy_tab)
        grid.pack(fill="x", pady=(18, 0))
        self._form_row(grid, 0, "Projets actifs maximum", ttk.Spinbox(grid, from_=1, to=20, width=9, textvariable=self.max_projects_var))
        self._form_row(grid, 1, "Mentions avant proposition", ttk.Spinbox(grid, from_=2, to=30, width=9, textvariable=self.min_mentions_var))
        self._form_row(grid, 2, "Étapes autonomes par jour", ttk.Spinbox(grid, from_=1, to=200, width=9, textvariable=self.max_steps_var))
        self._form_row(grid, 3, "Expiration d’une permission", ttk.Spinbox(grid, from_=1, to=168, width=9, textvariable=self.permission_timeout_var), "Heures avant qu’une autorisation ponctuelle non utilisée expire.")
        backup_row = ttk.Frame(grid)
        ttk.Spinbox(backup_row, from_=0, to=720, width=8, textvariable=self.backup_hours_var).pack(side="left")
        ttk.Label(backup_row, text="heures · conserver").pack(side="left", padx=7)
        ttk.Spinbox(backup_row, from_=1, to=100, width=7, textvariable=self.backup_keep_var).pack(side="left")
        ttk.Label(backup_row, text="copies").pack(side="left", padx=7)
        self._form_row(grid, 5, "Sauvegarde automatique", backup_row, "0 désactive la sauvegarde automatique avant les cycles de sommeil.")
        ttk.Label(self.autonomy_tab, text="Les commandes système et l’accès réseau autonome restent interdits par défaut. Une autorisation du Centre Luma est précise, temporaire et à usage unique.", style="Subtitle.TLabel", wraplength=760).pack(anchor="w", pady=(16, 0))

    def _build_interface(self):
        self._section_title(self.interface_tab, "Apparence et comportement", "Choisis une interface sombre ou claire et la manière dont Luma reste présente sur le PC.")
        self.theme_var = tk.StringVar()
        self.notifications_var = tk.BooleanVar()
        self.keep_running_var = tk.BooleanVar()
        self.confirm_quit_var = tk.BooleanVar()
        self.tray_var = tk.BooleanVar()
        self.autostart_var = tk.BooleanVar()
        theme_row = ttk.Frame(self.interface_tab)
        ttk.Radiobutton(theme_row, text="Sombre", variable=self.theme_var, value="dark").pack(side="left")
        ttk.Radiobutton(theme_row, text="Clair", variable=self.theme_var, value="light").pack(side="left", padx=18)
        theme_row.pack(anchor="w", pady=(0, 15))
        ttk.Checkbutton(self.interface_tab, text="Afficher les notifications système", variable=self.notifications_var).pack(anchor="w", pady=5)
        ttk.Checkbutton(self.interface_tab, text="Continuer en arrière-plan lorsque la fenêtre est fermée", variable=self.keep_running_var).pack(anchor="w", pady=5)
        ttk.Checkbutton(self.interface_tab, text="Demander confirmation avant de quitter réellement", variable=self.confirm_quit_var).pack(anchor="w", pady=5)
        ttk.Checkbutton(self.interface_tab, text="Afficher une icône dans la zone de notification si le module optionnel est installé", variable=self.tray_var).pack(anchor="w", pady=5)
        if os.name == "nt":
            ttk.Checkbutton(self.interface_tab, text="Démarrer automatiquement avec Windows", variable=self.autostart_var).pack(anchor="w", pady=5)

    def load_values(self):
        cfg = self.core.cfg
        self.name_var.set(cfg.agent.name)
        self.owner_var.set(cfg.agent.owner_name)
        self.personality_var.set(cfg.agent.personality)
        self.cooldown_var.set(cfg.agent.intervention_cooldown_minutes)
        self.quiet_start_var.set(cfg.agent.quiet_hours_start)
        self.quiet_end_var.set(cfg.agent.quiet_hours_end)
        self.start_min_var.set(cfg.agent.start_minimized)
        self.adaptive_interventions_var.set(cfg.agent.adaptive_interventions)
        provider = cfg.llm.provider if cfg.llm.provider in ID_TO_LABEL else "ollama"
        if provider == "auto":
            provider = next((p for p in cfg.llm.fallback_order if p in ID_TO_LABEL), "ollama")
        self.provider_var.set(ID_TO_LABEL.get(provider, ID_TO_LABEL["ollama"]))
        self.model_var.set(getattr(cfg.llm, MODEL_ATTR[provider]))
        self.auto_var.set(cfg.llm.provider == "auto")
        self.base_url_var.set(cfg.llm.custom_base_url)
        self.cloud_background_var.set(cfg.llm.allow_cloud_background)
        self.temperature_var.set(cfg.llm.temperature)
        self.max_tokens_var.set(cfg.llm.max_tokens)
        self.observe_window_var.set(cfg.privacy.observe_active_window)
        self.observe_idle_var.set(cfg.privacy.observe_idle_time)
        self.read_contents_var.set(cfg.privacy.read_file_contents)
        self.paused_var.set(cfg.privacy.paused)
        self.watch_dir_var.set(cfg.privacy.watch_directories[0] if cfg.privacy.watch_directories else "")
        self.allow_projects_var.set(cfg.autonomy.allow_new_projects)
        self.require_confirmation_var.set(cfg.autonomy.require_confirmation_for_actions)
        self.max_projects_var.set(cfg.autonomy.max_active_projects)
        self.min_mentions_var.set(cfg.autonomy.project_min_mentions)
        self.max_steps_var.set(cfg.autonomy.max_autonomous_steps_per_day)
        self.permission_timeout_var.set(cfg.autonomy.permission_timeout_hours)
        self.backup_hours_var.set(cfg.memory.automatic_backup_hours)
        self.backup_keep_var.set(cfg.memory.backup_keep_count)
        self.theme_var.set(cfg.ui.theme)
        self.notifications_var.set(cfg.ui.show_notifications)
        self.keep_running_var.set(cfg.ui.keep_running_on_close)
        self.confirm_quit_var.set(cfg.ui.confirm_quit)
        self.tray_var.set(cfg.ui.show_tray_icon)
        self.autostart_var.set(cfg.ui.autostart_windows)
        self._provider_changed()

    def provider_id(self) -> str:
        return LABEL_TO_ID.get(self.provider_var.get(), "ollama")

    def _provider_changed(self, _event=None):
        provider = self.provider_id()
        self.model_var.set(getattr(self.core.cfg.llm, MODEL_ATTR[provider]))
        needs_key = provider != "ollama"
        self.key_entry.configure(state="normal" if needs_key else "disabled")
        self.key_status.configure(text=self.core.secrets.masked(provider, self.core.cfg.llm.custom_api_key_env) if needs_key else "aucune clé requise")
        self.create_key_btn.configure(state="normal" if provider in KEY_URLS else "disabled")
        if provider == "custom":
            self.base_url_label.grid()
            self.base_url_entry.grid()
        else:
            self.base_url_label.grid_remove()
            self.base_url_entry.grid_remove()

    def _apply_to_config(self):
        cfg = self.core.cfg
        provider = self.provider_id()
        cfg.agent.name = self.name_var.get().strip() or "Luma"
        cfg.agent.owner_name = self.owner_var.get().strip() or "User"
        cfg.agent.personality = self.personality_var.get().strip() or cfg.agent.personality
        cfg.agent.intervention_cooldown_minutes = max(5, int(self.cooldown_var.get()))
        cfg.agent.quiet_hours_start = max(0, min(23, int(self.quiet_start_var.get())))
        cfg.agent.quiet_hours_end = max(0, min(23, int(self.quiet_end_var.get())))
        cfg.agent.start_minimized = bool(self.start_min_var.get())
        cfg.agent.adaptive_interventions = bool(self.adaptive_interventions_var.get())
        cfg.llm.provider = "auto" if self.auto_var.get() else provider
        setattr(cfg.llm, MODEL_ATTR[provider], self.model_var.get().strip())
        cfg.llm.custom_base_url = self.base_url_var.get().strip()
        cfg.llm.allow_cloud_background = bool(self.cloud_background_var.get())
        cfg.llm.temperature = max(0.0, min(2.0, float(self.temperature_var.get())))
        cfg.llm.max_tokens = max(128, min(8192, int(self.max_tokens_var.get())))
        cfg.privacy.observe_active_window = bool(self.observe_window_var.get())
        cfg.privacy.observe_idle_time = bool(self.observe_idle_var.get())
        cfg.privacy.read_file_contents = bool(self.read_contents_var.get())
        cfg.privacy.paused = bool(self.paused_var.get())
        folder = self.watch_dir_var.get().strip()
        cfg.privacy.watch_directories = [folder] if folder else []
        cfg.autonomy.allow_new_projects = bool(self.allow_projects_var.get())
        cfg.autonomy.require_confirmation_for_actions = bool(self.require_confirmation_var.get())
        cfg.autonomy.max_active_projects = max(1, int(self.max_projects_var.get()))
        cfg.autonomy.project_min_mentions = max(2, int(self.min_mentions_var.get()))
        cfg.autonomy.max_autonomous_steps_per_day = max(1, int(self.max_steps_var.get()))
        cfg.autonomy.permission_timeout_hours = max(1, min(168, int(self.permission_timeout_var.get())))
        cfg.memory.automatic_backup_hours = max(0, min(720, int(self.backup_hours_var.get())))
        cfg.memory.backup_keep_count = max(1, min(100, int(self.backup_keep_var.get())))
        cfg.ui.theme = self.theme_var.get() if self.theme_var.get() in {"dark", "light"} else "dark"
        cfg.ui.show_notifications = bool(self.notifications_var.get())
        cfg.ui.keep_running_on_close = bool(self.keep_running_var.get())
        cfg.ui.confirm_quit = bool(self.confirm_quit_var.get())
        cfg.ui.show_tray_icon = bool(self.tray_var.get())
        cfg.ui.autostart_windows = bool(self.autostart_var.get()) if os.name == "nt" else False
        key = self.api_key_var.get().strip()
        if key:
            self.core.secrets.set(provider, key)
            self.api_key_var.set("")
        return provider

    def save(self):
        old_theme = self.core.cfg.ui.theme
        try:
            provider = self._apply_to_config()
            save_config(self.core.cfg, self.core.config_path)
            self._apply_windows_autostart()
            self.core.reload_configuration()
            changed = old_theme != self.core.cfg.ui.theme
            self.status_var.set(f"Réglages enregistrés. Fournisseur : {provider}." + (" L’interface va être reconstruite." if changed else ""))
            self.on_saved(changed)
        except (ValueError, TypeError, OSError) as exc:
            messagebox.showerror("Réglages", f"Impossible d’enregistrer : {exc}", parent=self)

    def detect_models(self):
        try:
            provider = self._apply_to_config()
            save_config(self.core.cfg, self.core.config_path)
        except Exception as exc:
            self.status_var.set(f"Configuration invalide : {exc}")
            return
        self.status_var.set("Recherche des modèles disponibles…")
        def worker():
            try:
                models = list_provider_models(self.core.cfg.llm, self.core.secrets, provider)
                self.after(0, lambda: self._show_models(models))
            except Exception as exc:
                self.after(0, lambda: self.status_var.set(f"Détection impossible : {exc}"))
        threading.Thread(target=worker, daemon=True).start()

    def _show_models(self, models: list[str]):
        self.model_combo.configure(values=models)
        if models and self.model_var.get() not in models:
            self.model_var.set(models[0])
        self.status_var.set(f"{len(models)} modèle(s) détecté(s)." if models else "Aucun modèle détecté.")

    def test_provider(self):
        try:
            provider = self._apply_to_config()
            save_config(self.core.cfg, self.core.config_path)
        except Exception as exc:
            self.status_var.set(f"Configuration invalide : {exc}")
            return
        self.status_var.set("Test de connexion en cours…")
        def worker():
            try:
                router = build_llm(self.core.cfg.llm, self.core.secrets)
                result = router.test_provider(provider)
                self.after(0, lambda: self.status_var.set(f"Connexion réussie : {result.provider} / {result.model} — {result.latency_ms} ms."))
            except LLMError as exc:
                self.after(0, lambda: self.status_var.set(f"Échec du test : {exc}"))
            except Exception as exc:
                self.after(0, lambda: self.status_var.set(f"Erreur : {exc}"))
        threading.Thread(target=worker, daemon=True).start()

    def open_key_page(self):
        url = KEY_URLS.get(self.provider_id())
        if url:
            webbrowser.open(url)

    def open_key_manager(self):
        window = tk.Toplevel(self)
        window.title("Clés API")
        window.geometry("760x560")
        window.configure(bg=self.palette.bg)
        outer = ttk.Frame(window, padding=18)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Clés API protégées", font=("Segoe UI Semibold", 17)).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(outer, text="Les anciennes clés ne sont jamais réaffichées. Saisis seulement celles à ajouter ou remplacer.", style="Subtitle.TLabel", wraplength=700).grid(row=1, column=0, columnspan=4, sticky="w", pady=(3, 14))
        entries: dict[str, tuple[ttk.Entry, ttk.Label]] = {}
        row_index = 2
        for provider, label in PROVIDERS:
            if provider == "ollama":
                continue
            short_label = label.split(" — ", 1)[0]
            ttk.Label(outer, text=short_label).grid(row=row_index, column=0, sticky="w", pady=6)
            status = ttk.Label(outer, text=self.core.secrets.masked(provider, self.core.cfg.llm.custom_api_key_env), style="Subtitle.TLabel")
            status.grid(row=row_index, column=1, sticky="w", padx=8)
            entry = ttk.Entry(outer, show="•")
            entry.grid(row=row_index, column=2, sticky="ew", padx=8)
            entries[provider] = (entry, status)
            ttk.Button(outer, text="Effacer", command=lambda p=provider, s=status: self._clear_key(p, s)).grid(row=row_index, column=3)
            row_index += 1
        outer.columnconfigure(2, weight=1)
        result_var = tk.StringVar()
        ttk.Label(outer, textvariable=result_var, style="Subtitle.TLabel").grid(row=row_index, column=0, columnspan=3, sticky="w", pady=(14, 0))
        def save_keys():
            changed = 0
            for provider, (entry, status) in entries.items():
                value = entry.get().strip()
                if value:
                    self.core.secrets.set(provider, value)
                    entry.delete(0, "end")
                    status.configure(text=self.core.secrets.masked(provider, self.core.cfg.llm.custom_api_key_env))
                    changed += 1
            result_var.set(f"{changed} clé(s) enregistrée(s)." if changed else "Aucune nouvelle clé saisie.")
            self._provider_changed()
        ttk.Button(outer, text="Enregistrer les clés", style="Primary.TButton", command=save_keys).grid(row=row_index + 1, column=3, sticky="e", pady=14)

    def _clear_key(self, provider: str, status: ttk.Label):
        self.core.secrets.set(provider, "")
        status.configure(text="non configurée")
        self._provider_changed()

    def choose_folder(self):
        path = filedialog.askdirectory(title="Dossier que Luma peut observer", parent=self)
        if path:
            self.watch_dir_var.set(path)

    def _apply_windows_autostart(self):
        if os.name != "nt":
            return
        root = Path(self.core.config_path).resolve().parent
        script = root / ("install_autostart_windows.ps1" if self.core.cfg.ui.autostart_windows else "uninstall_autostart_windows.ps1")
        if script.exists():
            try:
                subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], cwd=root, capture_output=True, text=True, timeout=20, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except (OSError, subprocess.SubprocessError):
                pass

    def open_diagnostic(self):
        root = Path(self.core.config_path).resolve().parent
        command = [os.sys.executable, str(root / "diagnose_luma.py"), "--online"]
        try:
            subprocess.Popen(command, cwd=root, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        except OSError as exc:
            self.status_var.set(f"Impossible d’ouvrir le diagnostic : {exc}")
