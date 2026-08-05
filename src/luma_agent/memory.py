from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
import math
import re
from typing import Iterable

from .db import Database
from .llm import BaseLLM, LLMError


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def tokenize(text: str) -> set[str]:
    return set(re.findall(r"[A-Za-zÀ-ÿ0-9_-]{3,}", text.lower()))


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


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
            raise
        value = json.loads(match.group(0))
        return value if isinstance(value, dict) else {}


def _age_days(iso: str) -> float:
    try:
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 86400)
    except Exception:
        return 999.0


class MemorySystem:
    def __init__(self, db: Database, llm: BaseLLM, working_limit: int = 100):
        self.db = db
        self.llm = llm
        self.working_limit = working_limit

    def observe(self, kind: str, payload: str, source: str = "system", importance: float = 0.2) -> int:
        payload = payload.strip()
        if not payload:
            return 0
        cur = self.db.execute(
            "INSERT INTO observations(created_at,kind,payload,source,importance) VALUES(?,?,?,?,?)",
            (now_iso(), kind, payload[:12000], source, max(0.0, min(1.0, importance))),
        )
        return int(cur.lastrowid)

    def remember(
        self,
        memory_type: str,
        title: str,
        content: str,
        importance: float,
        confidence: float,
        source_ids: Iterable[int] = (),
        tags: Iterable[str] = (),
    ) -> int:
        ts = now_iso()
        cur = self.db.execute(
            """INSERT INTO memories(created_at,updated_at,memory_type,title,content,importance,confidence,source_ids,tags)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (
                ts, ts, memory_type, title.strip()[:220], content.strip()[:6000],
                max(0.0, min(1.0, importance)), max(0.0, min(1.0, confidence)),
                json.dumps([int(x) for x in source_ids]),
                json.dumps(sorted({str(x).strip().lower() for x in tags if str(x).strip()})),
            ),
        )
        return int(cur.lastrowid)

    def recall(self, query: str, limit: int = 8) -> list[dict]:
        q = query.strip().lower()
        q_tokens = tokenize(q)
        rows = self.db.query("SELECT * FROM memories WHERE archived=0")
        scored: list[tuple[float, object]] = []
        for row in rows:
            tags = " ".join(json.loads(row["tags"] or "[]"))
            combined = f"{row['title']} {row['content']} {tags}".lower()
            content_tokens = tokenize(combined)
            intersection = len(q_tokens & content_tokens)
            query_coverage = intersection / max(1, len(q_tokens))
            lexical = jaccard(q_tokens, content_tokens)
            phrase_bonus = 0.18 if q and len(q) >= 5 and q in combined else 0.0
            type_bonus = 0.08 if row["memory_type"] == "explicit" else 0.03 if row["memory_type"] == "preference" else 0.0
            recency = math.exp(-_age_days(row["updated_at"]) / 180.0)
            score = (
                query_coverage * 0.42 + lexical * 0.24 + phrase_bonus +
                float(row["importance"]) * 0.14 + float(row["confidence"]) * 0.10 +
                recency * 0.05 + type_bonus
            )
            if q_tokens and intersection == 0:
                score *= 0.18
            scored.append((score, row))
        ordered = sorted(scored, key=lambda x: x[0], reverse=True)
        selected = [(score, row) for score, row in ordered if score >= 0.06][:limit]
        if not selected and ordered:
            selected = ordered[: min(2, limit)]
        result = []
        for score, row in selected:
            self.db.execute(
                "UPDATE memories SET access_count=access_count+1,last_accessed_at=? WHERE id=?",
                (now_iso(), row["id"]),
            )
            result.append({**dict(row), "score": score})
        return result

    def working_set(self) -> list[dict]:
        rows = self.db.query("SELECT * FROM observations ORDER BY id DESC LIMIT ?", (self.working_limit,))
        return [dict(r) for r in reversed(rows)]

    def unconsolidated(self, limit: int = 500) -> list[dict]:
        rows = self.db.query("SELECT * FROM observations WHERE consolidated=0 ORDER BY id ASC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def _cluster(self, observations: list[dict]) -> list[list[dict]]:
        clusters: list[list[dict]] = []
        signatures: list[set[str]] = []
        for obs in observations:
            tokens = tokenize(obs["payload"])
            best_idx, best_score = -1, 0.0
            for idx, sig in enumerate(signatures):
                score = jaccard(tokens, sig)
                if score > best_score:
                    best_idx, best_score = idx, score
            threshold = 0.14 if obs["kind"] in {"focus_session", "active_window"} else 0.18
            if best_idx >= 0 and best_score >= threshold:
                clusters[best_idx].append(obs)
                signatures[best_idx] |= tokens
            else:
                clusters.append([obs])
                signatures.append(set(tokens))
        return clusters

    def _fallback_summary(self, cluster: list[dict]) -> tuple[str, float, list[str], list[str]]:
        words = Counter(w for o in cluster for w in tokenize(o["payload"]))
        tags = [w for w, _ in words.most_common(6)]
        average = sum(float(o["importance"]) for o in cluster) / len(cluster)
        if len(cluster) == 1:
            summary = cluster[0]["payload"][:700]
        else:
            summary = f"Activité répétée autour de {', '.join(tags[:4]) if tags else 'plusieurs éléments'} ({len(cluster)} observations)."
        return summary, average, tags, []

    def consolidate(self, max_observations: int = 500, max_llm_clusters: int = 12) -> dict:
        observations = self.unconsolidated(max_observations)
        if not observations:
            return {"processed": 0, "created": 0, "discarded_noise": 0, "digest": "Aucun nouveau souvenir à consolider."}
        clusters = self._cluster(observations)
        created = 0
        discarded = 0
        digest_parts: list[str] = []
        llm_calls = 0
        for idx, cluster in enumerate(clusters, start=1):
            max_importance = max(float(o["importance"]) for o in cluster)
            # Transient single window switches are retained as observations but not promoted to durable memories.
            if len(cluster) == 1 and cluster[0]["kind"] == "active_window" and max_importance < 0.12:
                discarded += 1
                continue
            raw = "\n".join(f"- [{o['kind']} | source={o['source']}] {o['payload']}" for o in cluster)
            system = (
                "Tu consolides une mémoire personnelle locale. Retourne uniquement un objet JSON avec summary, "
                "importance (0..1), tags (liste courte), unresolved (liste courte). Ne transforme pas une hypothèse en fait, "
                "ne fabrique rien et conserve les détails réellement utiles."
            )
            try:
                if llm_calls >= max(0, max_llm_clusters):
                    raise LLMError("budget de consolidation atteint")
                data = _json_object(self.llm.complete(system, raw))
                llm_calls += 1
                summary = str(data.get("summary", "")).strip() or raw[:700]
                importance = float(data.get("importance", 0.4))
                tags = [str(t).strip().lower() for t in data.get("tags", []) if str(t).strip()][:8]
                unresolved = [str(x).strip() for x in data.get("unresolved", []) if str(x).strip()][:4]
            except (LLMError, json.JSONDecodeError, TypeError, ValueError):
                summary, importance, tags, unresolved = self._fallback_summary(cluster)
            title = (", ".join(tags[:3]) or cluster[0]["kind"]).capitalize()
            content = summary
            if unresolved:
                content += " Points ouverts : " + "; ".join(unresolved)
            kinds = {o["kind"] for o in cluster}
            memory_type = "episodic" if len(cluster) == 1 and kinds & {"journal", "file_changed", "conversation"} else "semantic"
            confidence = min(0.95, 0.56 + 0.045 * len(cluster))
            if all(o["source"] == "user" for o in cluster):
                confidence = min(0.96, confidence + 0.12)
            self.remember(
                memory_type,
                title,
                content,
                importance=max(max_importance, min(1.0, importance)),
                confidence=confidence,
                source_ids=[int(o["id"]) for o in cluster],
                tags=tags,
            )
            created += 1
            digest_parts.append(summary)
        ids = [int(o["id"]) for o in observations]
        placeholders = ",".join("?" for _ in ids)
        self.db.execute(f"UPDATE observations SET consolidated=1 WHERE id IN ({placeholders})", tuple(ids))
        return {
            "processed": len(observations),
            "created": created,
            "discarded_noise": discarded,
            "llm_calls": llm_calls,
            "digest": " ".join(digest_parts)[:1600] or "Les événements transitoires ont été rangés sans créer de souvenir durable.",
        }

    def merge_near_duplicates(self) -> int:
        rows = [dict(r) for r in self.db.query(
            "SELECT * FROM memories WHERE archived=0 AND memory_type IN ('semantic','episodic') ORDER BY id ASC"
        )]
        merged = 0
        consumed: set[int] = set()
        for i, left in enumerate(rows):
            if left["id"] in consumed:
                continue
            lt = tokenize(left["title"] + " " + left["content"])
            for right in rows[i + 1:]:
                if right["id"] in consumed or left["memory_type"] != right["memory_type"]:
                    continue
                rt = tokenize(right["title"] + " " + right["content"])
                if jaccard(lt, rt) < 0.74:
                    continue
                left_sources = set(json.loads(left["source_ids"] or "[]"))
                right_sources = set(json.loads(right["source_ids"] or "[]"))
                left_tags = set(json.loads(left["tags"] or "[]"))
                right_tags = set(json.loads(right["tags"] or "[]"))
                combined = left["content"]
                if right["content"] not in combined:
                    combined += " " + right["content"]
                self.db.execute(
                    """UPDATE memories SET content=?,importance=?,confidence=?,source_ids=?,tags=?,updated_at=? WHERE id=?""",
                    (
                        combined[:6000], max(left["importance"], right["importance"]),
                        max(left["confidence"], right["confidence"]),
                        json.dumps(sorted(left_sources | right_sources)), json.dumps(sorted(left_tags | right_tags)),
                        now_iso(), left["id"],
                    ),
                )
                self.db.execute("UPDATE memories SET archived=1 WHERE id=?", (right["id"],))
                consumed.add(right["id"])
                merged += 1
        return merged

    def create_dream_links(self, limit: int = 50) -> int:
        """Create auditable associations. Associations never become facts automatically."""
        rows = [dict(r) for r in self.db.query(
            "SELECT * FROM memories WHERE archived=0 AND memory_type!='sleep_digest' ORDER BY importance DESC,id DESC LIMIT ?",
            (limit,),
        )]
        created = 0
        for i, left in enumerate(rows):
            left_tags = set(json.loads(left["tags"] or "[]"))
            left_tokens = tokenize(left["content"])
            for right in rows[i + 1:]:
                right_tags = set(json.loads(right["tags"] or "[]"))
                right_tokens = tokenize(right["content"])
                shared_tags = left_tags & right_tags
                lexical = jaccard(left_tokens, right_tokens)
                if not shared_tags or lexical >= 0.66:
                    continue
                strength = min(0.9, 0.34 + 0.12 * len(shared_tags) + 0.24 * lexical)
                rationale = "Pont associatif exploratoire via " + ", ".join(sorted(shared_tags)[:4])
                a, b = sorted((int(left["id"]), int(right["id"])))
                before = self.db.one(
                    "SELECT id FROM memory_links WHERE source_memory_id=? AND target_memory_id=? AND relation='association'",
                    (a, b),
                )
                if before is None:
                    self.db.execute(
                        """INSERT INTO memory_links(created_at,source_memory_id,target_memory_id,relation,strength,rationale)
                           VALUES(?,?,?,?,?,?)""",
                        (now_iso(), a, b, "association", strength, rationale),
                    )
                    created += 1
                if created >= 12:
                    return created
        return created

    def learn_preference(self, key: str, value: str, explicit: bool = False):
        key, value = key.strip(), value.strip()
        if not key or not value:
            return
        current = self.db.one("SELECT * FROM preferences WHERE key=?", (key,))
        ts = now_iso()
        evidence = 3 if explicit else 1
        base_conf = 0.92 if explicit else 0.55
        if current is None:
            self.db.execute(
                "INSERT INTO preferences(key,value,confidence,evidence_count,updated_at) VALUES(?,?,?,?,?)",
                (key, value, base_conf, evidence, ts),
            )
            return
        count = int(current["evidence_count"]) + evidence
        if current["value"] == value:
            confidence = min(0.99, float(current["confidence"]) + (0.04 if explicit else 0.02))
            new_value = value
        elif explicit:
            confidence, new_value = 0.92, value
        else:
            confidence, new_value = max(0.30, float(current["confidence"]) - 0.08), current["value"]
        self.db.execute(
            "UPDATE preferences SET value=?,confidence=?,evidence_count=?,updated_at=? WHERE key=?",
            (new_value, confidence, count, ts, key),
        )

    def update_memory(self, memory_id: int, title: str, content: str, confidence: float | None = None) -> bool:
        row = self.db.one("SELECT id,confidence FROM memories WHERE id=?", (memory_id,))
        if row is None:
            return False
        self.db.execute(
            "UPDATE memories SET title=?,content=?,confidence=?,updated_at=?,archived=0 WHERE id=?",
            (title.strip()[:220], content.strip()[:6000], confidence if confidence is not None else row["confidence"], now_iso(), memory_id),
        )
        return True

    def archive_memory(self, memory_id: int) -> bool:
        row = self.db.one("SELECT memory_type FROM memories WHERE id=?", (memory_id,))
        if row is None or row["memory_type"] == "explicit":
            return False
        self.db.execute("UPDATE memories SET archived=1,updated_at=? WHERE id=?", (now_iso(), memory_id))
        return True

    def restore_memory(self, memory_id: int) -> bool:
        row = self.db.one("SELECT id FROM memories WHERE id=?", (memory_id,))
        if row is None:
            return False
        self.db.execute("UPDATE memories SET archived=0,updated_at=? WHERE id=?", (now_iso(), memory_id))
        return True

    def archive_low_value(self, older_than_days: int = 120, hard_delete: bool = False) -> int:
        rows = self.db.query(
            """SELECT id FROM memories
               WHERE archived=0 AND memory_type NOT IN ('explicit','sleep_digest')
               AND importance<0.28 AND confidence<0.65 AND access_count<2
               AND julianday('now') - julianday(created_at) > ?""",
            (older_than_days,),
        )
        ids = [int(r["id"]) for r in rows]
        if not ids:
            return 0
        placeholders = ",".join("?" for _ in ids)
        if hard_delete:
            self.db.execute(f"DELETE FROM memories WHERE id IN ({placeholders})", tuple(ids))
        else:
            self.db.execute(f"UPDATE memories SET archived=1 WHERE id IN ({placeholders})", tuple(ids))
        return len(ids)
