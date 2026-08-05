from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import json
import re

from .config import AutonomyConfig
from .db import Database
from .intervention import CandidateIntervention
from .llm import LLMError
from .memory import MemorySystem


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_object(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I | re.S).strip()
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.S)
        if not match:
            return {}
        value = json.loads(match.group(0))
        return value if isinstance(value, dict) else {}


class ProjectEngine:
    """Creates and advances bounded self-projects without performing risky actions."""

    STOPWORDS = {
        "fenêtre", "active", "fichier", "modifié", "activité", "pendant", "avec", "pour", "dans", "faire",
        "the", "and", "window", "user", "utilisateur", "travaille", "demande", "ouvre", "résultat", "nouvelle",
        "important", "numéro", "expérience", "google", "chrome", "firefox", "explorer", "visual", "studio",
        "code", "document", "discussion", "conversation", "luma", "test", "tests", "projet", "projets",
    }

    def __init__(self, db: Database, memory: MemorySystem, cfg: AutonomyConfig, owner_name: str = ""):
        self.db = db
        self.memory = memory
        self.cfg = cfg
        self.owner_name = owner_name.strip().lower()

    def all_projects(self, include_done: bool = True) -> list[dict]:
        where = "" if include_done else "WHERE status!='done'"
        rows = self.db.query(
            f"SELECT * FROM projects {where} ORDER BY CASE status WHEN 'waiting_user' THEN 0 WHEN 'active' THEN 1 WHEN 'paused' THEN 2 WHEN 'proposed' THEN 3 ELSE 4 END, priority DESC, updated_at DESC"
        )
        return [dict(r) for r in rows]

    def active_projects(self) -> list[dict]:
        rows = self.db.query(
            "SELECT * FROM projects WHERE status IN ('active','waiting_user','proposed') ORDER BY priority DESC, updated_at ASC"
        )
        return [dict(r) for r in rows]

    def project_events(self, project_id: int, limit: int = 30) -> list[dict]:
        rows = self.db.query(
            "SELECT * FROM project_events WHERE project_id=? ORDER BY id DESC LIMIT ?", (project_id, limit)
        )
        return [dict(r) for r in reversed(rows)]

    def create_project(
        self, title: str, purpose: str, next_step: str, origin: str = "agent", priority: float = 0.5,
        plan_steps: list[str] | None = None,
    ) -> int:
        ts = now_iso()
        cur = self.db.execute(
            """INSERT INTO projects(created_at,updated_at,title,purpose,status,priority,next_step,origin)
               VALUES(?,?,?,?,?,?,?,?)""",
            (ts, ts, title, purpose, "active", max(0.0, min(1.0, priority)), next_step, origin),
        )
        project_id = int(cur.lastrowid)
        self.db.execute(
            "INSERT INTO project_events(project_id,created_at,event_type,content) VALUES(?,?,?,?)",
            (project_id, ts, "created", purpose),
        )
        for index, step in enumerate(plan_steps or [], start=1):
            self.db.execute(
                "INSERT INTO project_events(project_id,created_at,event_type,content) VALUES(?,?,?,?)",
                (project_id, ts, "plan_step", f"{index}. {step}"),
            )
        return project_id

    def get_project(self, project_id: int) -> dict | None:
        row = self.db.one("SELECT * FROM projects WHERE id=?", (project_id,))
        return dict(row) if row else None

    def set_status(self, project_id: int, status: str) -> bool:
        allowed = {"active", "waiting_user", "paused", "proposed", "done"}
        if status not in allowed or self.get_project(project_id) is None:
            return False
        ts = now_iso()
        waiting_for = None if status in {"active", "paused", "done"} else self.get_project(project_id).get("waiting_for")
        progress = 1.0 if status == "done" else self.get_project(project_id).get("progress", 0.0)
        self.db.execute(
            "UPDATE projects SET status=?,waiting_for=?,progress=?,updated_at=? WHERE id=?",
            (status, waiting_for, progress, ts, project_id),
        )
        self.db.execute(
            "INSERT INTO project_events(project_id,created_at,event_type,content) VALUES(?,?,?,?)",
            (project_id, ts, "status", status),
        )
        return True

    def update_project(self, project_id: int, *, title: str | None = None, purpose: str | None = None,
                       next_step: str | None = None, priority: float | None = None) -> bool:
        current = self.get_project(project_id)
        if current is None:
            return False
        title = (title if title is not None else current["title"]).strip()[:140]
        purpose = (purpose if purpose is not None else current["purpose"]).strip()[:2000]
        next_step = (next_step if next_step is not None else current.get("next_step") or "").strip()[:1000]
        priority = float(current["priority"] if priority is None else max(0.0, min(1.0, priority)))
        self.db.execute(
            "UPDATE projects SET title=?,purpose=?,next_step=?,priority=?,updated_at=? WHERE id=?",
            (title, purpose, next_step, priority, now_iso(), project_id),
        )
        return True

    def add_note(self, project_id: int, content: str, event_type: str = "user_note") -> bool:
        if self.get_project(project_id) is None or not content.strip():
            return False
        ts = now_iso()
        self.db.execute(
            "INSERT INTO project_events(project_id,created_at,event_type,content) VALUES(?,?,?,?)",
            (project_id, ts, event_type, content.strip()[:3000]),
        )
        self.db.execute("UPDATE projects SET updated_at=? WHERE id=?", (ts, project_id))
        return True

    def _candidate_topic(self) -> tuple[str, int, list[str]] | None:
        rows = self.db.query(
            """SELECT payload,importance FROM observations
               WHERE julianday(created_at) >= julianday('now','-21 days')
               ORDER BY id DESC LIMIT 500"""
        )
        scores: Counter[str] = Counter()
        counts: Counter[str] = Counter()
        surfaces: dict[str, Counter[str]] = defaultdict(Counter)
        evidence: dict[str, list[str]] = defaultdict(list)
        for row in rows:
            payload = str(row["payload"])
            weight = 0.7 + float(row["importance"])
            seen: set[str] = set()
            for surface in re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9_-]{3,}", payload):
                key = surface.lower()
                if key in self.STOPWORDS or key == self.owner_name or key.isdigit() or len(key) > 45:
                    continue
                if key in seen:
                    continue
                seen.add(key)
                scores[key] += weight
                counts[key] += 1
                surfaces[key][surface] += 1
                if len(evidence[key]) < 8:
                    evidence[key].append(payload[:280])
        candidates = [k for k, n in counts.items() if n >= self.cfg.project_min_mentions]
        if not candidates:
            return None
        def rank(k: str):
            surface = surfaces[k].most_common(1)[0][0]
            # Product/project names such as NeuronForge are usually more useful than ordinary words or first names.
            entity_bonus = 3.0 if any(ch.isupper() for ch in surface[1:]) or any(ch.isdigit() for ch in surface) else 0.0
            return scores[k] + entity_bonus, counts[k], len(surface)

        key = max(candidates, key=rank)
        surface = surfaces[key].most_common(1)[0][0]
        return surface, counts[key], evidence[key]

    def _plan_with_llm(self, topic: str, evidence: list[str]) -> tuple[str, str, str, list[str]]:
        system = (
            "Tu planifies un petit projet autonome personnel. Retourne uniquement un JSON avec title, purpose, "
            "next_step et steps (3 à 5 étapes). Le projet doit être concret, utile à l'utilisateur, réalisable par analyse "
            "et préparation locale. N'invente pas de résultats et ne prévois aucune action risquée ou externe."
        )
        prompt = f"Thème récurrent: {topic}\nÉléments observés:\n" + "\n".join(f"- {x}" for x in evidence)
        try:
            data = _json_object(self.memory.llm.complete(system, prompt))
            title = str(data.get("title", "")).strip()
            purpose = str(data.get("purpose", "")).strip()
            next_step = str(data.get("next_step", "")).strip()
            steps = [str(x).strip() for x in data.get("steps", []) if str(x).strip()][:5]
            if title and purpose and next_step:
                return title[:140], purpose[:800], next_step[:500], steps
        except (LLMError, json.JSONDecodeError, TypeError, ValueError):
            pass
        return (
            f"Comprendre et améliorer : {topic}",
            f"Explorer le thème récurrent « {topic} », clarifier le problème et produire une proposition concrète utile à l'utilisateur.",
            "Rassembler les souvenirs liés, identifier une question précise et comparer plusieurs directions possibles.",
            ["Rassembler les éléments existants", "Formuler une hypothèse", "Préparer une expérience ou un prototype", "Demander un choix seulement si nécessaire"],
        )

    def maybe_create_project(self) -> int | None:
        if not self.cfg.allow_new_projects or len(self.active_projects()) >= self.cfg.max_active_projects:
            return None
        topic = self._candidate_topic()
        if topic is None:
            return None
        name, count, evidence = topic
        duplicate = self.db.one(
            "SELECT id FROM projects WHERE lower(title) LIKE ? AND status!='done'", (f"%{name.lower()}%",)
        )
        if duplicate:
            return None
        recent = self.db.one(
            """SELECT id FROM projects WHERE julianday('now')-julianday(created_at) < ?/24.0
               ORDER BY id DESC LIMIT 1""",
            (self.cfg.project_creation_cooldown_hours,),
        )
        if recent:
            return None
        title, purpose, next_step, steps = self._plan_with_llm(name, evidence)
        return self.create_project(
            title=title,
            purpose=purpose + f" Le thème a été observé {count} fois récemment.",
            next_step=next_step,
            priority=min(0.85, 0.44 + count * 0.035),
            plan_steps=steps,
        )

    def _daily_budget_available(self) -> bool:
        row = self.db.one(
            """SELECT COUNT(*) AS n FROM project_events
               WHERE event_type IN ('progress','research_note') AND date(created_at)=date('now')"""
        )
        return int(row["n"]) < self.cfg.max_autonomous_steps_per_day if row else True

    def _advance_with_llm(self, project: dict, related: list[dict]) -> tuple[str, str | None, str]:
        evidence = "\n".join(f"- {m['title']}: {m['content']}" for m in related[:5]) or "Aucun souvenir pertinent."
        history = "\n".join(f"- {e['event_type']}: {e['content']}" for e in self.project_events(int(project["id"]), 12))
        system = (
            "Tu avances d'une seule étape un projet personnel borné. Retourne uniquement un JSON avec note, next_step, "
            "needs_user (booléen), question. N'affirme aucun résultat non testé. Tu peux analyser et préparer, mais pas "
            "exécuter de commande, contacter quelqu'un, publier, supprimer ou dépenser sans permission."
        )
        prompt = f"Projet: {project['title']}\nBut: {project['purpose']}\nHistorique:\n{history}\nÉléments utiles:\n{evidence}"
        try:
            data = _json_object(self.memory.llm.complete(system, prompt))
            note = str(data.get("note", "")).strip()
            next_step = str(data.get("next_step", "")).strip()
            needs_user = bool(data.get("needs_user", False))
            question = str(data.get("question", "")).strip() if needs_user else None
            if note and next_step:
                return note[:1400], question[:500] if question else None, next_step[:600]
        except (LLMError, json.JSONDecodeError, TypeError, ValueError):
            pass
        if related:
            note = f"J'ai relié le projet au souvenir « {related[0]['title']} » et vérifié qu'il reste cohérent avec son but."
            next_step = f"Transformer cette piste en hypothèse testable: {related[0]['content'][:260]}"
        else:
            note = "Je n'ai pas encore assez d'éléments fiables pour avancer sans inventer."
            next_step = "Obtenir un exemple ou une contrainte supplémentaire de l'utilisateur."
        return note, None if related else "Peux-tu me donner un exemple concret ou une contrainte pour ce projet ?", next_step

    def tick(self) -> CandidateIntervention | None:
        self.maybe_create_project()
        projects = self.active_projects()
        if not projects or not self._daily_budget_available():
            return None
        project = projects[0]
        updated = datetime.fromisoformat(project["updated_at"])
        age = datetime.now(timezone.utc) - updated
        if project["status"] == "waiting_user":
            if age < timedelta(hours=self.cfg.project_reminder_after_hours):
                return None
            latest_reminder = self.db.one(
                "SELECT created_at FROM project_events WHERE project_id=? AND event_type='reminder' ORDER BY id DESC LIMIT 1",
                (project["id"],),
            )
            if latest_reminder and datetime.now(timezone.utc) - datetime.fromisoformat(latest_reminder["created_at"]) < timedelta(hours=12):
                return None
            message = f"Pour mon projet « {project['title']} », j'ai besoin de toi : {project['waiting_for'] or 'choisir la prochaine direction'}."
            self.db.execute(
                "INSERT INTO project_events(project_id,created_at,event_type,content) VALUES(?,?,?,?)",
                (project["id"], now_iso(), "reminder", message),
            )
            return CandidateIntervention("project_help", message, 0.42, 0.92, 0.75, 0.52)
        if age < timedelta(minutes=self.cfg.project_step_interval_minutes):
            return None
        related = self.memory.recall(project["title"] + " " + project["purpose"], limit=5)
        note, question, next_step = self._advance_with_llm(project, related)
        progress = min(0.92, float(project["progress"]) + 0.10)
        status = "waiting_user" if question else "active"
        waiting_for = question
        if progress >= 0.72 and not question:
            status = "waiting_user"
            waiting_for = "relire la piste produite et me dire si je dois la tester, la simplifier ou l'abandonner"
        ts = now_iso()
        self.db.execute(
            "UPDATE projects SET updated_at=?,next_step=?,progress=?,status=?,waiting_for=? WHERE id=?",
            (ts, next_step, progress, status, waiting_for, project["id"]),
        )
        self.db.execute(
            "INSERT INTO project_events(project_id,created_at,event_type,content) VALUES(?,?,?,?)",
            (project["id"], ts, "research_note", note),
        )
        self.db.execute(
            "INSERT INTO project_events(project_id,created_at,event_type,content) VALUES(?,?,?,?)",
            (project["id"], ts, "progress", next_step),
        )
        if waiting_for:
            self.db.execute(
                "INSERT INTO project_events(project_id,created_at,event_type,content) VALUES(?,?,?,?)",
                (project["id"], ts, "help_requested", waiting_for),
            )
            return CandidateIntervention(
                "project_help",
                f"J'ai avancé sur « {project['title']} ». J'ai besoin de ton avis : {waiting_for}.",
                0.48, 0.88, 0.78, 0.45,
            )
        return None

    def apply_guidance(self, project_id: int, guidance: str) -> bool:
        project = self.db.one("SELECT id FROM projects WHERE id=? AND status!='done'", (project_id,))
        guidance = guidance.strip()
        if project is None or not guidance:
            return False
        ts = now_iso()
        self.db.execute(
            "INSERT INTO project_events(project_id,created_at,event_type,content) VALUES(?,?,?,?)",
            (project_id, ts, "user_guidance", guidance),
        )
        self.db.execute(
            "UPDATE projects SET status='active',waiting_for=NULL,next_step=?,updated_at=? WHERE id=?",
            (f"Intégrer la consigne de l'utilisateur: {guidance[:500]}", ts, project_id),
        )
        return True

    def mark_done(self, project_id: int, conclusion: str = "") -> bool:
        row = self.db.one("SELECT id FROM projects WHERE id=?", (project_id,))
        if row is None:
            return False
        ts = now_iso()
        self.db.execute("UPDATE projects SET status='done',progress=1.0,updated_at=?,waiting_for=NULL WHERE id=?", (ts, project_id))
        self.db.execute(
            "INSERT INTO project_events(project_id,created_at,event_type,content) VALUES(?,?,?,?)",
            (project_id, ts, "completed", conclusion or "Projet marqué comme terminé."),
        )
        return True
