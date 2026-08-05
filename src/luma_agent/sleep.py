from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .config import MemoryConfig
from .db import Database
from .memory import MemorySystem
from .notifier import Notifier


def now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(slots=True)
class SleepReport:
    processed: int
    created: int
    discarded_noise: int
    archived: int
    merged: int
    links_created: int
    llm_calls: int
    digest: str


class SleepManager:
    """Replay, compression, associative linking and reversible forgetting."""

    def __init__(self, db: Database, memory: MemorySystem, notifier: Notifier, cfg: MemoryConfig, agent_name: str):
        self.db = db
        self.memory = memory
        self.notifier = notifier
        self.cfg = cfg
        self.agent_name = agent_name

    def last_sleep_at(self) -> datetime | None:
        row = self.db.one("SELECT started_at FROM sleep_sessions ORDER BY id DESC LIMIT 1")
        return datetime.fromisoformat(row["started_at"]) if row else None

    def should_sleep(self, idle_seconds: float | None = None, force: bool = False) -> tuple[bool, str]:
        if force:
            return True, "sommeil demandé"
        last = self.last_sleep_at()
        if last and now() - last < timedelta(minutes=self.cfg.sleep_min_interval_minutes):
            return False, "intervalle minimal"
        pending = self.db.one("SELECT COUNT(*) AS n FROM observations WHERE consolidated=0")
        n = int(pending["n"]) if pending else 0
        if n == 0:
            return False, "mémoire à jour"
        if idle_seconds is not None and idle_seconds >= self.cfg.sleep_after_idle_minutes * 60 and n >= 5:
            return True, "ordinateur inactif et mémoire à consolider"
        local_hour = datetime.now().hour
        if 1 <= local_hour < 6 and n >= 12:
            return True, "période nocturne calme"
        if n >= max(30, self.cfg.working_memory_limit):
            return True, "mémoire de travail saturée"
        return False, "pas nécessaire"

    def run(self, reason: str) -> SleepReport:
        started = now().isoformat()
        cur = self.db.execute("INSERT INTO sleep_sessions(started_at,reason) VALUES(?,?)", (started, reason))
        sleep_id = int(cur.lastrowid)
        self.notifier.send(
            self.agent_name,
            "Je vais dormir un peu. Je rejoue les événements récents, compacte ce qui compte, relie les idées sans les confondre avec des faits et range le bruit.",
        )
        result = self.memory.consolidate(
            max_observations=self.cfg.max_observations_per_sleep,
            max_llm_clusters=self.cfg.max_llm_consolidations_per_sleep,
        )
        merged = self.memory.merge_near_duplicates()
        links_created = self.memory.create_dream_links()
        archived = self.memory.archive_low_value(
            older_than_days=self.cfg.auto_archive_after_days,
            hard_delete=self.cfg.hard_delete,
        )
        digest = result["digest"] or "Sommeil calme, aucun changement important."
        if result.get("discarded_noise"):
            digest += f" {result['discarded_noise']} événement(s) transitoire(s) ont été rangés sans devenir des souvenirs durables."
        if links_created:
            digest += f" {links_created} pont(s) associatif(s) ont été conservés comme hypothèses exploratoires, jamais comme faits."
        self.db.execute(
            """UPDATE sleep_sessions SET ended_at=?,observations_processed=?,memories_created=?,memories_archived=?,digest=?
               WHERE id=?""",
            (now().isoformat(), result["processed"], result["created"], archived, digest, sleep_id),
        )
        if result["processed"] > 0:
            self.memory.remember(
                "sleep_digest", "Résumé de sommeil", digest,
                importance=0.48, confidence=0.90, tags=["sommeil", "consolidation"],
            )
        self.notifier.send(
            self.agent_name,
            f"Je suis réveillé. {result['processed']} observations traitées, {result['created']} souvenirs créés, "
            f"{result.get('discarded_noise', 0)} bruits écartés, {merged} doublon(s) fusionné(s), "
            f"{links_created} lien(s) exploratoire(s) et {archived} souvenir(s) archivé(s).",
        )
        return SleepReport(
            result["processed"], result["created"], result.get("discarded_noise", 0), archived,
            merged, links_created, result.get("llm_calls", 0), digest,
        )
