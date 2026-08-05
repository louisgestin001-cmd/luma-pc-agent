from __future__ import annotations

from pathlib import Path
import os
import subprocess
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

from .config import Config, load_config, save_config
from .llm import LLMError, build_llm, list_provider_models
from .resources import asset_path
from .secrets import SecretStore
from .ui_theme import apply_theme, palette_for


PROVIDERS = [
    ("ollama", "Ollama local — gratuit, privé, recommandé avec ta RTX"),
    ("openrouter", "OpenRouter — une clé pour beaucoup de modèles"),
    ("openai", "OpenAI"),
    ("anthropic", "Anthropic / Claude"),
    ("gemini", "Google Gemini"),
    ("groq", "Groq — très rapide"),
    ("mistral", "Mistral AI"),
    ("deepseek", "DeepSeek"),
    ("custom", "Serveur compatible OpenAI"),
]
LABEL_TO_ID = {label: pid for pid, label in PROVIDERS}
ID_TO_LABEL = {pid: label for pid, label in PROVIDERS}
KEY_URLS = {
    "openai": "https://platform.openai.com/api-keys",
    "anthropic": "https://console.anthropic.com/settings/keys",
    "gemini": "https://aistudio.google.com/apikey",
    "openrouter": "https://openrouter.ai/settings/keys",
    "groq": "https://console.groq.com/keys",
    "mistral": "https://console.mistral.ai/api-keys",
    "deepseek": "https://platform.deepseek.com/api_keys",
}

MODEL_ATTR = {
    "ollama": "ollama_model",
    "openrouter": "openrouter_model",
    "openai": "openai_model",
    "anthropic": "anthropic_model",
    "gemini": "gemini_model",
    "groq": "groq_model",
    "mistral": "mistral_model",
    "deepseek": "deepseek_model",
    "custom": "custom_model",
}


class SetupWizard:
    def __init__(self, root: tk.Tk, config_path: str = "config.toml"):
        self.root = root
        self.path = Path(config_path)
        self.cfg: Config = load_config(self.path)
        self.secrets = SecretStore(self.path.resolve().parent / "data" / "secrets.bin")
        self.palette = palette_for(self.cfg.ui.theme)
        apply_theme(self.root, self.palette)
        self.root.title("Configurer Luma")
        try:
            icon = asset_path("luma.png", self.path.resolve().parent)
            if icon.exists():
                self._icon_image = tk.PhotoImage(file=str(icon))
                self.root.iconphoto(True, self._icon_image)
        except (tk.TclError, OSError):
            pass
        self.root.geometry("760x800")
        self.root.minsize(720, 720)
        self.root.resizable(True, True)
        self._build()

    def _build(self):
        frame = ttk.Frame(self.root, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Configurer Luma", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        ttk.Label(frame, text="Tu peux utiliser un modèle local, une clé API, ou les deux avec secours automatique.", wraplength=640).pack(anchor="w", pady=(4, 18))

        form = ttk.Frame(frame)
        form.pack(fill="x")
        self.name = tk.StringVar(value=self.cfg.agent.name)
        self.owner = tk.StringVar(value=self.cfg.agent.owner_name)
        self.auto = tk.BooleanVar(value=self.cfg.llm.provider == "auto")
        current_provider = self.cfg.llm.provider if self.cfg.llm.provider in ID_TO_LABEL else "ollama"
        self.provider = tk.StringVar(value=ID_TO_LABEL[current_provider])
        self.model = tk.StringVar(value=getattr(self.cfg.llm, MODEL_ATTR[current_provider]))
        self.key = tk.StringVar()
        self.base_url = tk.StringVar(value=self.cfg.llm.custom_base_url)
        self.observe_window = tk.BooleanVar(value=self.cfg.privacy.observe_active_window)
        self.observe_idle = tk.BooleanVar(value=self.cfg.privacy.observe_idle_time)
        self.watch_dir = tk.StringVar(value=(self.cfg.privacy.watch_directories[0] if self.cfg.privacy.watch_directories else ""))
        self.start_min = tk.BooleanVar(value=self.cfg.agent.start_minimized)
        self.cloud_background = tk.BooleanVar(value=self.cfg.llm.allow_cloud_background)
        self.autostart = tk.BooleanVar(value=self.cfg.ui.autostart_windows)

        self._row(form, 0, "Nom de l’IA", ttk.Entry(form, textvariable=self.name, width=46))
        self._row(form, 1, "Ton prénom", ttk.Entry(form, textvariable=self.owner, width=46))
        combo = ttk.Combobox(form, textvariable=self.provider, values=[x[1] for x in PROVIDERS], state="readonly", width=43)
        combo.bind("<<ComboboxSelected>>", self._provider_changed)
        self._row(form, 2, "Fournisseur", combo)
        model_tools = ttk.Frame(form)
        self.model_combo = ttk.Combobox(model_tools, textvariable=self.model, width=35)
        self.model_combo.pack(side="left", fill="x", expand=True)
        ttk.Button(model_tools, text="Détecter…", command=self.detect_models).pack(side="right", padx=(6, 0))
        self._row(form, 3, "Modèle", model_tools)
        self.key_entry = ttk.Entry(form, textvariable=self.key, show="•", width=46)
        self._row(form, 4, "Clé API", self.key_entry)
        key_tools = ttk.Frame(form)
        key_tools.grid(row=5, column=1, sticky="ew", pady=(0, 8))
        self.key_hint = ttk.Label(key_tools, text="Laisse vide pour conserver la clé déjà enregistrée.", foreground="#555")
        self.key_hint.pack(side="left")
        self.key_link = ttk.Button(key_tools, text="Créer une clé", command=self.open_key_page)
        self.key_link.pack(side="right")
        self.base_row_label = ttk.Label(form, text="URL personnalisée")
        self.base_row_entry = ttk.Entry(form, textvariable=self.base_url, width=46)
        self.base_row_label.grid(row=6, column=0, sticky="w", pady=6)
        self.base_row_entry.grid(row=6, column=1, sticky="ew", pady=6)

        ttk.Checkbutton(frame, text="Choisir automatiquement un fournisseur de secours si le principal échoue", variable=self.auto).pack(anchor="w", pady=(14, 2))
        ttk.Checkbutton(
            frame,
            text="Autoriser les API cloud pour le sommeil et les projets en arrière-plan (peut coûter de l’argent)",
            variable=self.cloud_background,
        ).pack(anchor="w", pady=2)
        ttk.Label(
            frame,
            text="Par défaut, les clés cloud servent au dialogue seulement. Le travail de fond utilise Ollama ou le moteur gratuit intégré.",
            foreground="#555", wraplength=640,
        ).pack(anchor="w", padx=(22, 0), pady=(0, 4))
        ttk.Separator(frame).pack(fill="x", pady=14)
        ttk.Label(frame, text="Ce que Luma peut observer", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Checkbutton(frame, text="Titre de la fenêtre active (jamais les touches tapées)", variable=self.observe_window).pack(anchor="w", pady=3)
        ttk.Checkbutton(frame, text="Durée d’inactivité pour choisir un bon moment pour dormir", variable=self.observe_idle).pack(anchor="w", pady=3)
        folder = ttk.Frame(frame)
        folder.pack(fill="x", pady=6)
        ttk.Label(folder, text="Dossier de projet optionnel").pack(side="left")
        ttk.Entry(folder, textvariable=self.watch_dir).pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(folder, text="Choisir…", command=self.choose_folder).pack(side="right")
        ttk.Checkbutton(frame, text="Démarrer minimisé", variable=self.start_min).pack(anchor="w", pady=3)
        if os.name == "nt":
            ttk.Checkbutton(frame, text="Démarrer automatiquement avec Windows", variable=self.autostart).pack(anchor="w", pady=3)

        self.status = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.status, wraplength=640).pack(anchor="w", pady=(14, 8))
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", side="bottom")
        ttk.Button(buttons, text="Tester la connexion", command=self.test).pack(side="left")
        ttk.Button(buttons, text="Toutes les clés…", command=self.open_key_manager).pack(side="left", padx=8)
        ttk.Button(buttons, text="Enregistrer", command=self.save).pack(side="right")
        ttk.Button(buttons, text="Enregistrer et fermer", command=lambda: self.save(close=True)).pack(side="right", padx=8)
        self._provider_changed()

    @staticmethod
    def _row(parent, row: int, label: str, widget):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=7, padx=(0, 12))
        widget.grid(row=row, column=1, sticky="ew", pady=7)
        parent.columnconfigure(1, weight=1)

    def provider_id(self) -> str:
        return LABEL_TO_ID[self.provider.get()]

    def _provider_changed(self, _event=None):
        provider = self.provider_id()
        self.model.set(getattr(self.cfg.llm, MODEL_ATTR[provider]))
        needs_key = provider != "ollama"
        self.key_entry.configure(state="normal" if needs_key else "disabled")
        configured = self.secrets.masked(provider, self.cfg.llm.custom_api_key_env)
        self.key_hint.configure(text=(f"Clé actuelle: {configured}. Laisse vide pour la conserver." if needs_key else "Aucune clé nécessaire pour Ollama."))
        if provider in KEY_URLS:
            self.key_link.configure(state="normal")
        else:
            self.key_link.configure(state="disabled")
        visible = provider == "custom"
        if visible:
            self.base_row_label.grid()
            self.base_row_entry.grid()
        else:
            self.base_row_label.grid_remove()
            self.base_row_entry.grid_remove()

    def detect_models(self):
        try:
            provider = self._apply()
        except Exception as exc:
            self.status.set(f"Erreur de configuration: {exc}")
            return
        self.status.set("Recherche des modèles disponibles…")
        def worker():
            try:
                models = list_provider_models(self.cfg.llm, self.secrets, provider)
                def show():
                    self.model_combo.configure(values=models)
                    if models and self.model.get() not in models:
                        self.model.set(models[0])
                    self.status.set(f"{len(models)} modèle(s) détecté(s). Tu peux en choisir un dans la liste." if models else "Aucun modèle n’a été renvoyé.")
                self.root.after(0, show)
            except LLMError as exc:
                self.root.after(0, lambda: self.status.set(f"Détection impossible: {exc}"))
        threading.Thread(target=worker, daemon=True).start()

    def open_key_manager(self):
        window = tk.Toplevel(self.root)
        window.title("Toutes les clés API")
        window.geometry("720x500")
        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Gestion des clés API", font=("Segoe UI", 16, "bold")).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 12))
        ttk.Label(frame, text="Les nouvelles valeurs remplacent les anciennes. Les clés existantes ne sont jamais réaffichées.", wraplength=680).grid(row=1, column=0, columnspan=4, sticky="w", pady=(0, 12))
        entries = {}
        row_index = 2
        for provider, label in PROVIDERS:
            if provider == "ollama":
                continue
            ttk.Label(frame, text=label).grid(row=row_index, column=0, sticky="w", pady=5)
            status = ttk.Label(frame, text=self.secrets.masked(provider, self.cfg.llm.custom_api_key_env))
            status.grid(row=row_index, column=1, sticky="w", padx=8)
            entry = ttk.Entry(frame, show="•")
            entry.grid(row=row_index, column=2, sticky="ew", padx=8)
            entries[provider] = (entry, status)
            def clear_one(p=provider, st=status):
                self.secrets.set(p, "")
                st.configure(text="non configurée")
            ttk.Button(frame, text="Effacer", command=clear_one).grid(row=row_index, column=3, sticky="e")
            row_index += 1
        frame.columnconfigure(2, weight=1)
        result = tk.StringVar(value="")
        ttk.Label(frame, textvariable=result).grid(row=row_index, column=0, columnspan=4, sticky="w", pady=(12, 4))
        def save_all():
            changed = 0
            for provider, (entry, status) in entries.items():
                value = entry.get().strip()
                if value:
                    self.secrets.set(provider, value)
                    entry.delete(0, "end")
                    status.configure(text=self.secrets.masked(provider, self.cfg.llm.custom_api_key_env))
                    changed += 1
            result.set(f"{changed} clé(s) enregistrée(s)." if changed else "Aucune nouvelle clé saisie.")
            self._provider_changed()
        ttk.Button(frame, text="Enregistrer les nouvelles clés", command=save_all).grid(row=row_index + 1, column=3, sticky="e", pady=8)

    def open_key_page(self):
        url = KEY_URLS.get(self.provider_id())
        if url:
            webbrowser.open(url)

    def choose_folder(self):
        path = filedialog.askdirectory(title="Dossier que Luma peut surveiller")
        if path:
            self.watch_dir.set(path)

    def _apply(self):
        provider = self.provider_id()
        self.cfg.agent.name = self.name.get().strip() or "Luma"
        self.cfg.agent.owner_name = self.owner.get().strip() or "User"
        self.cfg.agent.start_minimized = self.start_min.get()
        self.cfg.llm.provider = "auto" if self.auto.get() else provider
        self.cfg.llm.allow_cloud_background = self.cloud_background.get()
        setattr(self.cfg.llm, MODEL_ATTR[provider], self.model.get().strip())
        if provider == "custom":
            self.cfg.llm.custom_base_url = self.base_url.get().strip()
        self.cfg.privacy.observe_active_window = self.observe_window.get()
        self.cfg.privacy.observe_idle_time = self.observe_idle.get()
        self.cfg.privacy.watch_directories = [self.watch_dir.get().strip()] if self.watch_dir.get().strip() else []
        self.cfg.ui.autostart_windows = self.autostart.get() if os.name == "nt" else False
        key = self.key.get().strip()
        if key:
            self.secrets.set(provider, key)
        save_config(self.cfg, self.path)
        self._apply_windows_autostart()
        return provider


    def _apply_windows_autostart(self):
        if os.name != "nt":
            return
        root = self.path.resolve().parent
        script = root / ("install_autostart_windows.ps1" if self.cfg.ui.autostart_windows else "uninstall_autostart_windows.ps1")
        if not script.exists():
            return
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                cwd=root, capture_output=True, text=True, timeout=20, check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            # Configuration remains saved; diagnostics can report an autostart issue later.
            return

    def save(self, close: bool = False):
        try:
            provider = self._apply()
            self.status.set(f"Configuration enregistrée. Fournisseur choisi: {provider}.")
            if close:
                self.root.after(250, self.root.destroy)
        except Exception as exc:
            messagebox.showerror("Erreur", str(exc))

    def test(self):
        try:
            provider = self._apply()
        except Exception as exc:
            messagebox.showerror("Erreur", str(exc))
            return
        self.status.set("Test en cours…")
        def worker():
            try:
                router = build_llm(self.cfg.llm, self.secrets)
                result = router.test_provider(provider)
                self.root.after(0, lambda: self.status.set(f"Connexion réussie: {result.provider} / {result.model} ({result.latency_ms} ms)."))
            except LLMError as exc:
                self.root.after(0, lambda: self.status.set(f"Échec du test: {exc}"))
            except Exception as exc:
                self.root.after(0, lambda: self.status.set(f"Erreur: {exc}"))
        threading.Thread(target=worker, daemon=True).start()


def cli_setup(config_path: str = "config.toml"):
    cfg = load_config(config_path)
    secrets = SecretStore(Path(config_path).resolve().parent / "data" / "secrets.bin")
    print("Configuration rapide de Luma")
    cfg.agent.name = input(f"Nom de l'IA [{cfg.agent.name}]: ").strip() or cfg.agent.name
    cfg.agent.owner_name = input(f"Ton prénom [{cfg.agent.owner_name}]: ").strip() or cfg.agent.owner_name
    print("Fournisseurs: " + ", ".join(x[0] for x in PROVIDERS))
    provider = input("Fournisseur [ollama]: ").strip().lower() or "ollama"
    if provider not in MODEL_ATTR:
        provider = "ollama"
    cfg.llm.provider = provider
    attr = MODEL_ATTR[provider]
    setattr(cfg.llm, attr, input(f"Modèle [{getattr(cfg.llm, attr)}]: ").strip() or getattr(cfg.llm, attr))
    if provider != "ollama":
        key = input("Clé API (elle sera protégée localement): ").strip()
        if key:
            secrets.set(provider, key)
    save_config(cfg, config_path)
    print("Configuration enregistrée.")


def main():
    try:
        root = tk.Tk()
        SetupWizard(root)
        root.mainloop()
    except tk.TclError:
        cli_setup()


if __name__ == "__main__":
    main()
