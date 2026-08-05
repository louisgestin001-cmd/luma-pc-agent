from __future__ import annotations

from datetime import datetime, timezone
import json
import re

from .config import Config
from .db import Database
from .llm import LLMError, RouterLLM
from .memory import MemorySystem


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _explicit_memory_request(text: str) -> tuple[str, str] | None:
    stripped = text.strip()
    if stripped.lower().startswith("/remember "):
        value = stripped[len("/remember "):].strip()
        if "|" in value:
            title, content = (part.strip() for part in value.split("|", 1))
            if content:
                return (title or "Souvenir explicite", content)
        if value:
            return ("Souvenir explicite", value)
    patterns = [
        r"(?i)^souviens[- ]toi que\s+(.+)$",
        r"(?i)^rappelle[- ]toi que\s+(.+)$",
        r"(?i)^m[ée]morise que\s+(.+)$",
        r"(?i)^remember that\s+(.+)$",
    ]
    for pattern in patterns:
        match = re.match(pattern, stripped, flags=re.S)
        if match:
            content = match.group(1).strip()
            title = " ".join(content.split()[:8]).rstrip(".,;:") or "Souvenir explicite"
            return (title[:120], content)
    return None


def _explicit_preference_request(text: str) -> tuple[str, str] | None:
    stripped = text.strip()
    if not stripped.lower().startswith("/prefer "):
        return None
    value = stripped[len("/prefer "):].strip()
    if "|" not in value:
        return None
    key, preference = (part.strip() for part in value.split("|", 1))
    return (key, preference) if key and preference else None


class DialogueEngine:
    def __init__(self, db: Database, memory: MemorySystem, llm: RouterLLM, cfg: Config):
        self.db = db
        self.memory = memory
        self.llm = llm
        self.cfg = cfg

    def _recent_dialogue(self, limit: int = 8) -> str:
        rows = self.db.query("SELECT role,content FROM conversations ORDER BY id DESC LIMIT ?", (limit,))
        return "\n".join(f"{r['role']}: {r['content']}" for r in reversed(rows))

    def _preferences(self) -> str:
        rows = self.db.query("SELECT key,value,confidence FROM preferences ORDER BY confidence DESC LIMIT 10")
        return "\n".join(f"- {r['key']}: {r['value']} (confiance {r['confidence']:.2f})" for r in rows)

    def _projects(self) -> str:
        rows = self.db.query("SELECT title,status,next_step,waiting_for,progress FROM projects WHERE status!='done' ORDER BY priority DESC LIMIT 5")
        return "\n".join(
            f"- {r['title']} [{r['status']}, {round(r['progress']*100)}%] prochaine étape={r['next_step']}; attente={r['waiting_for']}"
            for r in rows
        )

    def reply(self, user_text: str) -> str:
        user_text = user_text.strip()
        if not user_text:
            return ""
        saved_memory = _explicit_memory_request(user_text)
        saved_preference = _explicit_preference_request(user_text)
        if saved_memory:
            title, content = saved_memory
            self.memory.remember(
                "explicit", title, content, importance=0.95, confidence=0.99,
                tags=["explicite", "utilisateur"],
            )
        if saved_preference:
            self.memory.learn_preference(*saved_preference, explicit=True)
        self.memory.observe("conversation", user_text, "user", 0.5)
        self.db.execute("INSERT INTO conversations(created_at,role,content) VALUES(?,?,?)", (now_iso(), "user", user_text))
        recalled = self.memory.recall(user_text, limit=self.cfg.memory.recall_limit)
        memory_text = "\n".join(
            f"- [{m['memory_type']}; confiance {m['confidence']:.2f}] {m['title']}: {m['content']}"
            for m in recalled
        ) or "Aucun souvenir pertinent."
        system = f"""Tu es {self.cfg.agent.name}, un compagnon IA persistant vivant localement sur le PC de {self.cfg.agent.owner_name}.
Tu n'es pas conscient et tu ne dois jamais prétendre l'être. Ta personnalité est: {self.cfg.agent.personality}.
Tu parles en français naturel. Tu utilises les souvenirs avec prudence: une déduction faible n'est jamais présentée comme un fait.
Tu peux développer des projets bornés, mais toute action externe, commande, suppression, achat, publication ou message exige une permission claire.
Tu dois être utile, proactif sans être envahissant, et dire franchement lorsque tu ne sais pas.
"""
        prompt = f"""MESSAGE ACTUEL
{user_text}

SOUVENIRS RAPPELÉS
{memory_text}

PRÉFÉRENCES CONNUES
{self._preferences() or 'Aucune.'}

PROJETS ACTIFS
{self._projects() or 'Aucun.'}

CONVERSATION RÉCENTE
{self._recent_dialogue() or 'Début de conversation.'}

ACTION LOCALE DÉJÀ EFFECTUÉE
{f"Un souvenir explicite a été enregistré: {saved_memory[1]}" if saved_memory else f"Une préférence explicite a été enregistrée: {saved_preference[0]} = {saved_preference[1]}" if saved_preference else "Aucune."}

Réponds directement au message actuel. Ne récite pas le contexte. Confirme brièvement toute mémorisation déjà effectuée. Si tu proposes une action risquée, demande l'autorisation avant.
"""
        try:
            result = self.llm.complete_result(system, prompt)
            answer = result.text.strip()
            if result.provider == "heuristic" and saved_memory:
                answer = f"C’est enregistré comme souvenir explicite : {saved_memory[1]}"
            elif result.provider == "heuristic" and saved_preference:
                answer = f"Préférence enregistrée : {saved_preference[0]} = {saved_preference[1]}."
            self.db.execute(
                "INSERT INTO llm_calls(created_at,purpose,provider,model,latency_ms,success) VALUES(?,?,?,?,?,1)",
                (now_iso(), "dialogue", result.provider, result.model, result.latency_ms),
            )
            self.db.execute(
                "INSERT INTO conversations(created_at,role,content,provider,model,latency_ms) VALUES(?,?,?,?,?,?)",
                (now_iso(), "assistant", answer, result.provider, result.model, result.latency_ms),
            )
            self.memory.observe("conversation_reply", answer, self.cfg.agent.name, 0.28)
            return answer
        except LLMError as exc:
            self.db.execute(
                "INSERT INTO llm_calls(created_at,purpose,provider,model,latency_ms,success,error) VALUES(?,?,?,?,?,0,?)",
                (now_iso(), "dialogue", "router", "automatic", 0, str(exc)[:500]),
            )
            answer = f"Je n'arrive pas à joindre un modèle pour le moment. J'ai quand même enregistré ton message. Détail: {exc}"
            self.db.execute("INSERT INTO conversations(created_at,role,content) VALUES(?,?,?)", (now_iso(), "assistant", answer))
            return answer
