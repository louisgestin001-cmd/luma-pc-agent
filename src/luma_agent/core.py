from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import time
from pathlib import Path

from .backup import BackupError, BackupManager
from .config import Config, load_config
from .db import Database
from .dialogue import DialogueEngine
from .intervention import InterventionPolicy
from .llm import RouterLLM, build_llm
from .memory import MemorySystem
from .notifier import Notifier
from .observer import ActivityObserver
from .permissions import PermissionManager
from .presence import PresenceEngine
from .projects import ProjectEngine
from .secrets import SecretStore
from .sleep import SleepManager


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class LumaCore:
    def __init__(self, config_path: str | Path | None = None):
        self.config_path = Path(config_path or "config.toml").resolve()
        self.base_dir = self.config_path.parent
        self.cfg: Config = load_config(self.config_path)
        self.secrets = SecretStore(self.base_dir / "data" / "secrets.bin")
        database_path = Path(self.cfg.memory.database_path)
        if not database_path.is_absolute():
            database_path = self.base_dir / database_path
        self.restore_message = BackupManager.apply_pending_restore(self.base_dir, database_path)
        self.db = Database(database_path)
        self.llm: RouterLLM = build_llm(self.cfg.llm, self.secrets)
        self.background_llm: RouterLLM = build_llm(self.cfg.llm, self.secrets, background=True)
        self.memory = MemorySystem(self.db, self.background_llm, self.cfg.memory.working_memory_limit)
        self.observer = ActivityObserver(self.cfg.privacy)
        self.notifier = Notifier(self.cfg.agent.name, enabled=self.cfg.ui.show_notifications)
        self.projects = ProjectEngine(self.db, self.memory, self.cfg.autonomy, self.cfg.agent.owner_name)
        self.policy = InterventionPolicy(self.db, self.cfg.agent)
        self.sleep = SleepManager(self.db, self.memory, self.notifier, self.cfg.memory, self.cfg.agent.name)
        self.dialogue = DialogueEngine(self.db, self.memory, self.llm, self.cfg)
        self.permissions = PermissionManager(self.db, self.cfg.autonomy)
        self.presence = PresenceEngine(self.db)
        self.backups = BackupManager(
            self.base_dir,
            self.db,
            self.config_path,
            self.secrets.path,
            keep_count=self.cfg.memory.backup_keep_count,
        )
        self.last_project_tick = 0.0
        self.running = True
        self._restore_private_mode()
        if self.restore_message:
            self.db.set_kv("last_restore_message", self.restore_message)

    # ------------------------------------------------------------------
    # Runtime loop
    # ------------------------------------------------------------------
    def run_once(self) -> list[str]:
        messages: list[str] = []
        self._refresh_private_mode()
        for obs in self.observer.collect():
            self.memory.observe(obs.kind, obs.payload, obs.source, obs.importance)
        idle = self.observer.idle_seconds() if self.cfg.privacy.observe_idle_time else None
        current = time.monotonic()
        if current - self.last_project_tick >= self.cfg.agent.project_tick_seconds:
            candidate = self.projects.tick()
            self.last_project_tick = current
            if candidate:
                delivered = self.policy.can_interrupt(candidate, idle)
                intervention_id = self.policy.record(candidate, delivered)
                if delivered:
                    self.notifier.send(self.cfg.agent.name, candidate.message)
                    messages.append(candidate.message)
                    self.db.set_kv("last_delivered_intervention_id", str(intervention_id))
        should, reason = self.sleep.should_sleep(idle)
        if should:
            self._automatic_backup_if_due()
            report = self.sleep.run(reason)
            messages.append(report.digest)
        return messages

    def _automatic_backup_if_due(self) -> None:
        hours = max(0, int(self.cfg.memory.automatic_backup_hours))
        if hours <= 0:
            return
        raw = self.db.get_kv("last_automatic_backup")
        if raw:
            try:
                if utcnow() - datetime.fromisoformat(raw) < timedelta(hours=hours):
                    return
            except ValueError:
                pass
        try:
            info = self.backups.create("automatique", include_secrets=False)
            self.db.set_kv("last_automatic_backup", info.created_at)
        except (OSError, BackupError) as exc:
            self.db.set_kv("last_backup_error", str(exc)[:500])

    # ------------------------------------------------------------------
    # Privacy and presence
    # ------------------------------------------------------------------
    def _restore_private_mode(self) -> None:
        raw = self.db.get_kv("private_until")
        if not raw:
            return
        try:
            if datetime.fromisoformat(raw) > utcnow():
                self.cfg.privacy.paused = True
                self.observer.cfg.paused = True
            else:
                self.db.set_kv("private_until", "")
        except ValueError:
            self.db.set_kv("private_until", "")

    def _refresh_private_mode(self) -> None:
        raw = self.private_until()
        if not raw:
            return
        try:
            expired = datetime.fromisoformat(raw) <= utcnow()
        except ValueError:
            expired = True
        if expired:
            self.db.set_kv("private_until", "")
            self.cfg.privacy.paused = False
            self.observer.cfg.paused = False
            self.notifier.send(self.cfg.agent.name, "Le mode privé est terminé. L'observation des sources autorisées reprend.")

    def private_until(self) -> str | None:
        return self.db.get_kv("private_until") or None

    def start_private_mode(self, minutes: int | None = 60) -> str | None:
        self.cfg.privacy.paused = True
        self.observer.cfg.paused = True
        if minutes is None:
            self.db.set_kv("private_until", "")
            return None
        until = utcnow() + timedelta(minutes=max(1, int(minutes)))
        self.db.set_kv("private_until", until.isoformat())
        return until.isoformat()

    def end_private_mode(self) -> None:
        self.db.set_kv("private_until", "")
        self.cfg.privacy.paused = False
        self.observer.cfg.paused = False

    def presence_snapshot(self, sleeping: bool = False) -> dict:
        state = self.presence.snapshot(
            paused=self.cfg.privacy.paused,
            private_until=self.private_until(),
            sleeping=sleeping,
        )
        return {
            "key": state.key,
            "label": state.label,
            "message": state.message,
            "energy": state.energy,
            "attention": state.attention,
        }

    # ------------------------------------------------------------------
    # Feedback and permissions
    # ------------------------------------------------------------------
    def pending_interventions(self, limit: int = 50) -> list[dict]:
        rows = self.db.query(
            "SELECT * FROM interventions WHERE delivered=1 AND (user_response IS NULL OR user_response='') ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return [dict(r) for r in rows]

    def intervention_feedback(self, intervention_id: int, response: str) -> bool:
        allowed = {"useful", "later", "too_much", "dismissed"}
        if response not in allowed:
            return False
        row = self.db.one("SELECT id,user_response FROM interventions WHERE id=? AND delivered=1", (intervention_id,))
        if row is None or row["user_response"]:
            return False
        self.db.execute("UPDATE interventions SET user_response=? WHERE id=?", (response, intervention_id))
        key = f"intervention_feedback_{response}"
        current = int(self.db.get_kv(key, "0") or 0)
        self.db.set_kv(key, str(current + 1))
        return True

    # ------------------------------------------------------------------
    # Read models for the UI
    # ------------------------------------------------------------------
    def status(self) -> dict:
        def count(sql: str) -> int:
            row = self.db.one(sql)
            return int(row["n"]) if row else 0
        last = self.llm.last_result
        return {
            "observations": count("SELECT COUNT(*) AS n FROM observations"),
            "pending": count("SELECT COUNT(*) AS n FROM observations WHERE consolidated=0"),
            "memories": count("SELECT COUNT(*) AS n FROM memories WHERE archived=0"),
            "archived": count("SELECT COUNT(*) AS n FROM memories WHERE archived=1"),
            "projects": count("SELECT COUNT(*) AS n FROM projects WHERE status!='done'"),
            "provider": last.provider if last else (self.llm.preferred or "en attente"),
            "model": last.model if last else "—",
            "observation_paused": self.cfg.privacy.paused,
            "private_until": self.private_until(),
            "pending_permissions": count("SELECT COUNT(*) AS n FROM action_requests WHERE status='pending'"),
            "pending_interventions": count("SELECT COUNT(*) AS n FROM interventions WHERE delivered=1 AND (user_response IS NULL OR user_response='')"),
        }

    def project_rows(self) -> list[dict]:
        return self.projects.active_projects()

    def dashboard_snapshot(self) -> dict:
        status = self.status()
        last_sleep = self.db.one("SELECT * FROM sleep_sessions ORDER BY id DESC LIMIT 1")
        last_call = self.db.one("SELECT * FROM llm_calls ORDER BY id DESC LIMIT 1")
        waiting = self.db.one("SELECT COUNT(*) AS n FROM projects WHERE status='waiting_user'")
        today_calls = self.db.one("SELECT COUNT(*) AS n, SUM(CASE WHEN success=1 THEN 1 ELSE 0 END) AS ok FROM llm_calls WHERE date(created_at)=date('now')")
        return {
            **status,
            "last_sleep": dict(last_sleep) if last_sleep else None,
            "last_call": dict(last_call) if last_call else None,
            "waiting_projects": int(waiting["n"]) if waiting else 0,
            "calls_today": int(today_calls["n"] or 0) if today_calls else 0,
            "calls_ok_today": int(today_calls["ok"] or 0) if today_calls else 0,
            "presence": self.presence_snapshot(),
            "backup_count": len(self.backups.list()),
        }

    def recent_activity(self, limit: int = 40) -> list[dict]:
        rows = self.db.query(
            """SELECT created_at,'observation' AS category,kind AS subtype,payload AS content,source
               FROM observations
               UNION ALL
               SELECT created_at,'project' AS category,event_type AS subtype,content,'project #' || project_id AS source
               FROM project_events
               UNION ALL
               SELECT created_at,'intervention' AS category,category AS subtype,message,'agent' AS source
               FROM interventions
               UNION ALL
               SELECT created_at,'permission' AS category,capability AS subtype,description,status AS source
               FROM action_requests
               ORDER BY created_at DESC LIMIT ?""",
            (limit,),
        )
        return [dict(r) for r in rows]

    def sleep_history(self, limit: int = 40) -> list[dict]:
        return [dict(r) for r in self.db.query("SELECT * FROM sleep_sessions ORDER BY id DESC LIMIT ?", (limit,))]

    def conversation_history(self, limit: int = 80) -> list[dict]:
        rows = self.db.query("SELECT * FROM conversations ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in reversed(rows)]

    def llm_history(self, limit: int = 100) -> list[dict]:
        return [dict(r) for r in self.db.query("SELECT * FROM llm_calls ORDER BY id DESC LIMIT ?", (limit,))]

    def health_report(self) -> dict:
        db_ok, db_detail = self.db.quick_check()
        providers = self.llm.available_names()
        backups = self.backups.list()
        failed_calls = self.db.one("SELECT COUNT(*) AS n FROM llm_calls WHERE success=0 AND created_at>=datetime('now','-1 day')")
        return {
            "database_ok": db_ok,
            "database_detail": db_detail,
            "config_exists": self.config_path.exists(),
            "providers": providers,
            "backup_count": len(backups),
            "last_backup": backups[0].created_at if backups else None,
            "failed_calls_24h": int(failed_calls["n"]) if failed_calls else 0,
            "pending_permissions": len(self.permissions.pending()),
            "last_restore": self.db.get_kv("last_restore_message"),
            "last_backup_error": self.db.get_kv("last_backup_error"),
        }

    def toggle_observation(self) -> bool:
        self.db.set_kv("private_until", "")
        self.cfg.privacy.paused = not self.cfg.privacy.paused
        self.observer.cfg.paused = self.cfg.privacy.paused
        return self.cfg.privacy.paused

    def reload_configuration(self) -> None:
        """Reload safe runtime settings without losing the current SQLite session."""
        cfg = load_config(self.config_path)
        self.cfg = cfg
        self.llm = build_llm(cfg.llm, self.secrets)
        self.background_llm = build_llm(cfg.llm, self.secrets, background=True)
        self.memory.llm = self.background_llm
        self.memory.working_limit = cfg.memory.working_memory_limit
        self.observer.cfg = cfg.privacy
        self.notifier.app_name = cfg.agent.name
        self.notifier.enabled = cfg.ui.show_notifications
        self.projects.cfg = cfg.autonomy
        self.projects.owner_name = cfg.agent.owner_name.strip().lower()
        self.policy.cfg = cfg.agent
        self.sleep.cfg = cfg.memory
        self.sleep.agent_name = cfg.agent.name
        self.dialogue.llm = self.llm
        self.dialogue.cfg = cfg
        self.permissions.cfg = cfg.autonomy
        self.backups.keep_count = max(1, int(cfg.memory.backup_keep_count))
        self._restore_private_mode()

    def close(self):
        self.running = False
        self.db.close()
