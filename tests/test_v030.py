from __future__ import annotations

from pathlib import Path

from luma_agent.config import Config, load_config, save_config
from luma_agent.core import LumaCore
from luma_agent.projects import ProjectEngine
from luma_agent.ui_theme import DARK, LIGHT, palette_for


def make_core(tmp_path: Path) -> LumaCore:
    cfg = Config()
    cfg.memory.database_path = str(tmp_path / "luma.sqlite3")
    cfg.ui.show_notifications = False
    cfg.ui.show_tray_icon = False
    cfg.agent.project_tick_seconds = 999999
    path = tmp_path / "config.toml"
    save_config(cfg, path)
    return LumaCore(path)


def test_ui_config_roundtrip(tmp_path: Path):
    cfg = Config()
    cfg.ui.theme = "light"
    cfg.ui.confirm_quit = False
    cfg.ui.show_tray_icon = False
    cfg.ui.window_width = 1300
    path = tmp_path / "config.toml"
    save_config(cfg, path)
    loaded = load_config(path)
    assert loaded.ui.theme == "light"
    assert loaded.ui.confirm_quit is False
    assert loaded.ui.show_tray_icon is False
    assert loaded.ui.window_width == 1300


def test_palette_selection():
    assert palette_for("light") is LIGHT
    assert palette_for("LIGHT") is LIGHT
    assert palette_for("dark") is DARK
    assert palette_for("unknown") is DARK


def test_project_management_operations(tmp_path: Path):
    core = make_core(tmp_path)
    try:
        pid = core.projects.create_project("Interface", "Construire une vraie interface", "Créer la navigation", origin="user", priority=0.7)
        assert core.projects.get_project(pid)["status"] == "active"
        assert core.projects.update_project(pid, title="Interface v3", next_step="Tester les pages", priority=0.9)
        updated = core.projects.get_project(pid)
        assert updated["title"] == "Interface v3"
        assert updated["next_step"] == "Tester les pages"
        assert updated["priority"] == 0.9
        assert core.projects.add_note(pid, "Navigation validée")
        assert core.projects.set_status(pid, "paused")
        assert core.projects.get_project(pid)["status"] == "paused"
        assert core.projects.set_status(pid, "active")
        assert core.projects.set_status(pid, "done")
        assert core.projects.get_project(pid)["progress"] == 1.0
        assert core.projects.set_status(pid, "invalid") is False
        events = core.projects.project_events(pid, 50)
        assert any(event["event_type"] == "user_note" for event in events)
        assert any(event["event_type"] == "status" for event in events)
    finally:
        core.close()


def test_dashboard_and_histories(tmp_path: Path):
    core = make_core(tmp_path)
    try:
        core.memory.observe("window", "NeuronForge — Visual Studio Code", "desktop", 0.5)
        core.memory.remember("explicit", "Projet principal", "NeuronForge", 0.95, 0.99, tags=["projet"])
        core.projects.create_project("NeuronForge", "Tester une cellule", "Choisir le benchmark", origin="user")
        snapshot = core.dashboard_snapshot()
        assert snapshot["memories"] == 1
        assert snapshot["projects"] == 1
        assert snapshot["pending"] == 1
        assert isinstance(core.recent_activity(10), list)
        assert isinstance(core.sleep_history(10), list)
        assert isinstance(core.conversation_history(10), list)
        assert isinstance(core.llm_history(10), list)
    finally:
        core.close()
