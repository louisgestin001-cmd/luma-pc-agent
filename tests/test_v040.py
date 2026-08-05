from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import zipfile

from luma_agent.backup import BackupError, BackupManager
from luma_agent.config import Config, save_config
from luma_agent.core import LumaCore
from luma_agent.permissions import PermissionManager


def make_core(tmp_path: Path) -> LumaCore:
    cfg = Config()
    cfg.memory.database_path = str(tmp_path / "data" / "luma.sqlite3")
    cfg.ui.show_notifications = False
    cfg.ui.show_tray_icon = False
    cfg.agent.project_tick_seconds = 999999
    path = tmp_path / "config.toml"
    save_config(cfg, path)
    return LumaCore(path)


def test_backup_roundtrip_and_pending_restore(tmp_path: Path):
    core = make_core(tmp_path)
    try:
        core.memory.remember("explicit", "Avant", "mémoire originale", 0.9, 0.99)
        info = core.backups.create("test")
        assert Path(info.path).exists()
        assert info.database_ok
        core.memory.remember("explicit", "Après", "à supprimer par restauration", 0.9, 0.99)
        core.backups.schedule_restore(info.path)
        database_path = Path(core.cfg.memory.database_path)
    finally:
        core.close()

    result = BackupManager.apply_pending_restore(tmp_path, database_path)
    assert result and "restaurée" in result
    restored = make_core(tmp_path)
    try:
        titles = {r["title"] for r in restored.db.query("SELECT title FROM memories")}
        assert "Avant" in titles
        assert "Après" not in titles
        assert database_path.with_suffix(database_path.suffix + ".pre_restore").exists()
    finally:
        restored.close()


def test_invalid_backup_is_rejected(tmp_path: Path):
    core = make_core(tmp_path)
    try:
        bad = tmp_path / "bad.lumabackup"
        with zipfile.ZipFile(bad, "w") as archive:
            archive.writestr("metadata.json", json.dumps({"format": "luma-backup", "format_version": 1}))
        try:
            core.backups.inspect(bad)
        except BackupError:
            pass
        else:
            raise AssertionError("invalid backup should fail")
    finally:
        core.close()


def test_permission_is_precise_and_single_use(tmp_path: Path):
    core = make_core(tmp_path)
    try:
        manager: PermissionManager = core.permissions
        request_id = manager.request("write_files", "Créer rapport.txt dans le dossier choisi", {"path": "rapport.txt"})
        assert len(manager.pending()) == 1
        assert manager.decide(request_id, True)
        assert manager.consume(request_id)
        assert not manager.consume(request_id)
        row = core.db.one("SELECT status FROM action_requests WHERE id=?", (request_id,))
        assert row["status"] == "executed"
    finally:
        core.close()


def test_expired_permission_cannot_be_used(tmp_path: Path):
    core = make_core(tmp_path)
    try:
        request_id = core.permissions.request("network", "Contacter example.invalid")
        old = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        core.db.execute("UPDATE action_requests SET expires_at=? WHERE id=?", (old, request_id))
        assert not core.permissions.consume(request_id)
        assert core.db.one("SELECT status FROM action_requests WHERE id=?", (request_id,))["status"] == "expired"
    finally:
        core.close()


def test_private_mode_pauses_and_can_resume(tmp_path: Path):
    core = make_core(tmp_path)
    try:
        until = core.start_private_mode(30)
        assert until
        assert core.cfg.privacy.paused
        assert core.status()["private_until"] == until
        core.end_private_mode()
        assert not core.cfg.privacy.paused
        assert core.private_until() is None
    finally:
        core.close()


def test_intervention_feedback_is_recorded_once(tmp_path: Path):
    core = make_core(tmp_path)
    try:
        cur = core.db.execute(
            "INSERT INTO interventions(created_at,category,message,score,delivered) VALUES(?,?,?,?,1)",
            (datetime.now(timezone.utc).isoformat(), "project", "Besoin de ton choix", 0.8),
        )
        intervention_id = int(cur.lastrowid)
        assert core.intervention_feedback(intervention_id, "too_much")
        assert not core.intervention_feedback(intervention_id, "useful")
        assert core.db.get_kv("intervention_feedback_too_much") == "1"
        assert not core.pending_interventions()
    finally:
        core.close()


def test_presence_explains_waiting_state(tmp_path: Path):
    core = make_core(tmp_path)
    try:
        pid = core.projects.create_project("Projet", "But", "Choisir")
        core.db.execute("UPDATE projects SET status='waiting_user',waiting_for='Quel benchmark ?' WHERE id=?", (pid,))
        state = core.presence_snapshot()
        assert state["key"] == "waiting"
        assert "besoin" in state["message"].lower()
    finally:
        core.close()


def test_automatic_backup_respects_interval(tmp_path: Path):
    core = make_core(tmp_path)
    try:
        core.cfg.memory.automatic_backup_hours = 24
        core._automatic_backup_if_due()
        assert len(core.backups.list()) == 1
        core._automatic_backup_if_due()
        assert len(core.backups.list()) == 1
    finally:
        core.close()
