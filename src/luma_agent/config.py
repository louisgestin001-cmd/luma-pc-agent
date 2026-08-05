from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path
import json
import tomllib


@dataclass(slots=True)
class AgentConfig:
    name: str = "Luma"
    owner_name: str = "User"
    language: str = "fr"
    personality: str = "curieuse, chaleureuse, directe et honnête"
    tick_seconds: int = 10
    project_tick_seconds: int = 180
    intervention_cooldown_minutes: int = 45
    quiet_hours_start: int = 23
    quiet_hours_end: int = 8
    start_minimized: bool = False
    adaptive_interventions: bool = True


@dataclass(slots=True)
class PrivacyConfig:
    observe_active_window: bool = True
    observe_idle_time: bool = True
    watch_directories: list[str] = field(default_factory=list)
    read_file_contents: bool = False
    file_scan_interval_seconds: int = 30
    max_watched_files: int = 5000
    max_content_chars: int = 2400
    ignored_window_words: list[str] = field(default_factory=lambda: ["mot de passe", "password", "gestionnaire de mots de passe", "1password", "bitwarden", "keepass"])
    ignored_directories: list[str] = field(default_factory=lambda: [".git", ".venv", "venv", "node_modules", "__pycache__", ".idea", ".vscode", "data"])
    paused: bool = False


@dataclass(slots=True)
class MemoryConfig:
    database_path: str = "data/luma.sqlite3"
    working_memory_limit: int = 100
    recall_limit: int = 6
    sleep_after_idle_minutes: int = 35
    sleep_min_interval_minutes: int = 180
    max_observations_per_sleep: int = 300
    max_llm_consolidations_per_sleep: int = 12
    auto_archive_after_days: int = 120
    hard_delete: bool = False
    automatic_backup_hours: int = 24
    backup_keep_count: int = 10


@dataclass(slots=True)
class LLMConfig:
    # auto tries the configured providers, then the heuristic fallback.
    provider: str = "auto"
    fallback_order: list[str] = field(default_factory=lambda: [
        "ollama", "openrouter", "openai", "anthropic", "gemini", "groq", "mistral", "deepseek", "custom", "heuristic"
    ])
    timeout_seconds: int = 90
    temperature: float = 0.4
    max_tokens: int = 1200
    retry_count: int = 1
    # False protects against surprise API costs while Luma sleeps or advances projects.
    allow_cloud_background: bool = False

    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:9b"

    openai_model: str = "gpt-5-mini"
    anthropic_model: str = "claude-sonnet-5"
    gemini_model: str = "gemini-3.6-flash"
    openrouter_model: str = "openrouter/auto-beta"
    groq_model: str = "llama-3.3-70b-versatile"
    mistral_model: str = "mistral-small-latest"
    deepseek_model: str = "deepseek-v4-flash"

    custom_name: str = "Serveur compatible OpenAI"
    custom_base_url: str = ""
    custom_model: str = ""
    custom_api_key_env: str = "CUSTOM_LLM_API_KEY"


@dataclass(slots=True)
class AutonomyConfig:
    allow_new_projects: bool = True
    max_active_projects: int = 3
    project_min_mentions: int = 4
    project_creation_cooldown_hours: int = 24
    project_step_interval_minutes: int = 45
    project_reminder_after_hours: int = 8
    allow_shell_commands: bool = False
    allow_network: bool = False
    require_confirmation_for_actions: bool = True
    max_autonomous_steps_per_day: int = 20
    permission_timeout_hours: int = 24


@dataclass(slots=True)
class UIConfig:
    use_gui: bool = True
    show_notifications: bool = True
    keep_running_on_close: bool = True
    window_width: int = 1240
    window_height: int = 780
    autostart_windows: bool = False
    theme: str = "dark"
    compact_sidebar: bool = False
    confirm_quit: bool = True
    show_tray_icon: bool = True


@dataclass(slots=True)
class Config:
    agent: AgentConfig = field(default_factory=AgentConfig)
    privacy: PrivacyConfig = field(default_factory=PrivacyConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    autonomy: AutonomyConfig = field(default_factory=AutonomyConfig)
    ui: UIConfig = field(default_factory=UIConfig)


def _merge_dataclass(instance, values: dict):
    valid = {f.name for f in fields(instance)}
    for key, value in values.items():
        if key in valid:
            setattr(instance, key, value)
    return instance


def load_config(path: str | Path | None = None) -> Config:
    cfg = Config()
    path = Path(path or "config.toml")
    if not path.exists():
        return cfg
    with path.open("rb") as fh:
        raw = tomllib.load(fh)
    _merge_dataclass(cfg.agent, raw.get("agent", {}))
    _merge_dataclass(cfg.privacy, raw.get("privacy", {}))
    _merge_dataclass(cfg.memory, raw.get("memory", {}))
    _merge_dataclass(cfg.llm, raw.get("llm", {}))
    _merge_dataclass(cfg.autonomy, raw.get("autonomy", {}))
    _merge_dataclass(cfg.ui, raw.get("ui", {}))
    return cfg


def _toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    raise TypeError(f"Unsupported TOML value: {type(value)!r}")


def save_config(cfg: Config, path: str | Path = "config.toml") -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sections = ["agent", "privacy", "memory", "llm", "autonomy", "ui"]
    lines: list[str] = []
    for section in sections:
        lines.append(f"[{section}]")
        obj = getattr(cfg, section)
        for item in fields(obj):
            lines.append(f"{item.name} = {_toml_value(getattr(obj, item.name))}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
