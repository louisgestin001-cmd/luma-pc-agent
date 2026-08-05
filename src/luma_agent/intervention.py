from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .config import AgentConfig
from .db import Database


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(slots=True)
class CandidateIntervention:
    category: str
    message: str
    urgency: float
    confidence: float
    value: float
    interruption_cost: float = 0.5

    @property
    def score(self) -> float:
        return 0.34 * self.urgency + 0.28 * self.confidence + 0.38 * self.value - 0.42 * self.interruption_cost


class InterventionPolicy:
    def __init__(self, db: Database, cfg: AgentConfig):
        self.db = db
        self.cfg = cfg

    def _in_quiet_hours(self, hour: int) -> bool:
        start, end = self.cfg.quiet_hours_start, self.cfg.quiet_hours_end
        return hour >= start or hour < end if start > end else start <= hour < end

    def can_interrupt(self, candidate: CandidateIntervention, idle_seconds: float | None = None) -> bool:
        local_hour = datetime.now().hour
        if self._in_quiet_hours(local_hour) and candidate.urgency < 0.9:
            return False
        latest = self.db.one("SELECT created_at FROM interventions WHERE delivered=1 ORDER BY id DESC LIMIT 1")
        cooldown = float(self.cfg.intervention_cooldown_minutes)
        if getattr(self.cfg, "adaptive_interventions", True):
            useful = int(self.db.get_kv("intervention_feedback_useful", "0") or 0)
            later = int(self.db.get_kv("intervention_feedback_later", "0") or 0)
            too_much = int(self.db.get_kv("intervention_feedback_too_much", "0") or 0)
            factor = 1.0 + min(1.5, too_much * 0.20) + min(0.5, later * 0.08) - min(0.30, useful * 0.03)
            cooldown *= max(0.70, min(3.0, factor))
        if latest:
            last = datetime.fromisoformat(latest["created_at"])
            if utcnow() - last < timedelta(minutes=cooldown) and candidate.urgency < 0.92:
                return False
        cost = candidate.interruption_cost
        if idle_seconds is not None and idle_seconds > 90:
            cost *= 0.55
        effective = candidate.score + (candidate.interruption_cost - cost) * 0.42
        return effective >= 0.43

    def record(self, candidate: CandidateIntervention, delivered: bool) -> int:
        cur = self.db.execute(
            "INSERT INTO interventions(created_at,category,message,score,delivered) VALUES(?,?,?,?,?)",
            (utcnow().isoformat(), candidate.category, candidate.message, candidate.score, int(delivered)),
        )
        return int(cur.lastrowid)
