from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .db import Database


@dataclass(slots=True)
class PresenceState:
    key: str
    label: str
    message: str
    energy: float
    attention: float


class PresenceEngine:
    """Produces a transparent state from observable facts, not simulated consciousness."""

    def __init__(self, db: Database):
        self.db = db

    def snapshot(self, *, paused: bool, private_until: str | None, sleeping: bool = False) -> PresenceState:
        if sleeping:
            return PresenceState("sleeping", "En sommeil", "Je compacte les souvenirs et range le bruit.", 0.20, 0.10)
        if private_until:
            return PresenceState("private", "Mode privé", "Je n'observe plus l'activité autorisée jusqu'à la fin du mode privé.", 0.35, 0.10)
        if paused:
            return PresenceState("paused", "En retrait", "L'observation est en pause, mais la discussion et les souvenirs restent disponibles.", 0.40, 0.20)
        waiting = self.db.one("SELECT COUNT(*) AS n FROM projects WHERE status='waiting_user'")
        if waiting and int(waiting["n"]) > 0:
            return PresenceState("waiting", "En attente de toi", f"J'ai besoin de ton choix sur {int(waiting['n'])} projet(s).", 0.65, 0.85)
        pending = self.db.one("SELECT COUNT(*) AS n FROM observations WHERE consolidated=0")
        pending_n = int(pending["n"]) if pending else 0
        active = self.db.one("SELECT COUNT(*) AS n FROM projects WHERE status='active'")
        active_n = int(active["n"]) if active else 0
        hour = datetime.now().hour
        if 0 <= hour < 6:
            return PresenceState("quiet", "Calme", "Il est tard : je reste discrète et prépare le prochain sommeil.", 0.30, 0.30)
        if active_n:
            return PresenceState("focused", "Concentrée", f"Je garde {active_n} projet(s) au premier plan et {pending_n} observation(s) en mémoire de travail.", 0.78, 0.82)
        if pending_n:
            return PresenceState("curious", "Curieuse", f"J'ai {pending_n} observation(s) à relier au prochain sommeil.", 0.68, 0.65)
        return PresenceState("available", "Disponible", "La mémoire est à jour. Je reste disponible sans t'interrompre inutilement.", 0.62, 0.45)
