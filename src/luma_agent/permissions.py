from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json

from .config import AutonomyConfig
from .db import Database


def now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(slots=True)
class Capability:
    key: str
    label: str
    risk: str
    description: str


CAPABILITIES = {
    "read_files": Capability("read_files", "Lire les fichiers autorisés", "faible", "Lire uniquement les dossiers explicitement sélectionnés."),
    "write_files": Capability("write_files", "Créer ou modifier un fichier", "moyen", "Écrire dans un emplacement explicitement choisi."),
    "network": Capability("network", "Accéder au réseau", "moyen", "Contacter une adresse externe hors fournisseur IA."),
    "shell": Capability("shell", "Exécuter une commande", "élevé", "Lancer une commande locale visible et journalisée."),
    "delete": Capability("delete", "Supprimer un élément", "élevé", "Mettre à la corbeille ou supprimer un fichier."),
    "send_message": Capability("send_message", "Envoyer un message", "élevé", "Envoyer un mail, message ou publication au nom de l'utilisateur."),
    "install": Capability("install", "Installer un logiciel", "élevé", "Modifier les logiciels présents sur le PC."),
    "spend": Capability("spend", "Dépenser de l'argent", "critique", "Effectuer un achat ou engager un coût."),
}


class PermissionManager:
    """Auditable, single-purpose approvals. Approval never grants global access."""

    def __init__(self, db: Database, cfg: AutonomyConfig):
        self.db = db
        self.cfg = cfg

    def capabilities(self) -> list[dict]:
        out = []
        for cap in CAPABILITIES.values():
            enabled = {
                "network": bool(self.cfg.allow_network),
                "shell": bool(self.cfg.allow_shell_commands),
                "read_files": True,
            }.get(cap.key, False)
            out.append({"key": cap.key, "label": cap.label, "risk": cap.risk, "description": cap.description, "globally_enabled": enabled})
        return out

    def request(self, capability: str, description: str, payload: dict | None = None, project_id: int | None = None) -> int:
        if capability not in CAPABILITIES:
            raise ValueError(f"Capacité inconnue : {capability}")
        description = description.strip()
        if not description:
            raise ValueError("La demande doit décrire précisément l'action.")
        ts = now()
        expires = ts + timedelta(hours=max(1, int(self.cfg.permission_timeout_hours)))
        cur = self.db.execute(
            """INSERT INTO action_requests(created_at,expires_at,capability,description,payload,status,project_id)
               VALUES(?,?,?,?,?,'pending',?)""",
            (ts.isoformat(), expires.isoformat(), capability, description[:1000], json.dumps(payload or {}, ensure_ascii=False), project_id),
        )
        return int(cur.lastrowid)

    def pending(self) -> list[dict]:
        self.expire_old()
        rows = self.db.query("SELECT * FROM action_requests WHERE status='pending' ORDER BY created_at DESC")
        return [dict(r) for r in rows]

    def history(self, limit: int = 100) -> list[dict]:
        self.expire_old()
        return [dict(r) for r in self.db.query("SELECT * FROM action_requests ORDER BY id DESC LIMIT ?", (limit,))]

    def decide(self, request_id: int, approved: bool, note: str = "") -> bool:
        row = self.db.one("SELECT * FROM action_requests WHERE id=? AND status='pending'", (request_id,))
        if row is None:
            return False
        self.db.execute(
            "UPDATE action_requests SET status=?,decided_at=?,decision_note=? WHERE id=?",
            ("approved" if approved else "denied", now().isoformat(), note.strip()[:500], request_id),
        )
        return True

    def consume(self, request_id: int) -> bool:
        row = self.db.one("SELECT expires_at,status FROM action_requests WHERE id=?", (request_id,))
        if row is None:
            return False
        if datetime.fromisoformat(row["expires_at"]) < now():
            if row["status"] in {"pending", "approved"}:
                self.db.execute("UPDATE action_requests SET status='expired' WHERE id=?", (request_id,))
            return False
        if row["status"] != "approved":
            return False
        self.db.execute("UPDATE action_requests SET status='executed',executed_at=? WHERE id=?", (now().isoformat(), request_id))
        return True

    def expire_old(self) -> int:
        cur = self.db.execute(
            "UPDATE action_requests SET status='expired' WHERE status IN ('pending','approved') AND expires_at<?",
            (now().isoformat(),),
        )
        return max(0, int(cur.rowcount))
