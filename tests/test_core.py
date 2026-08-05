from pathlib import Path

from luma_agent.config import AgentConfig, AutonomyConfig, MemoryConfig
from luma_agent.db import Database
from luma_agent.intervention import CandidateIntervention, InterventionPolicy
from luma_agent.llm import HeuristicLLM
from luma_agent.memory import MemorySystem
from luma_agent.notifier import Notifier
from luma_agent.projects import ProjectEngine
from luma_agent.sleep import SleepManager


def build(tmp_path: Path):
    db = Database(tmp_path / "test.sqlite3")
    memory = MemorySystem(db, HeuristicLLM(), 20)
    return db, memory


def test_memory_consolidation(tmp_path):
    db, memory = build(tmp_path)
    for i in range(8):
        memory.observe("work", f"Travail sur NeuronForge test numéro {i}", "test", 0.5)
    result = memory.consolidate()
    assert result["processed"] == 8
    assert result["created"] >= 1
    assert db.one("SELECT COUNT(*) AS n FROM observations WHERE consolidated=0")["n"] == 0
    assert db.one("SELECT COUNT(*) AS n FROM memories")["n"] >= 1
    db.close()


def test_explicit_preference_wins(tmp_path):
    db, memory = build(tmp_path)
    memory.learn_preference("ton", "calme", explicit=False)
    memory.learn_preference("ton", "direct", explicit=True)
    row = db.one("SELECT * FROM preferences WHERE key='ton'")
    assert row["value"] == "direct"
    assert row["confidence"] >= 0.9
    db.close()


def test_project_emerges_from_repetition(tmp_path):
    db, memory = build(tmp_path)
    for _ in range(5):
        memory.observe("work", "Expérience NeuronForge architecture neurone", "test", 0.5)
    engine = ProjectEngine(db, memory, AutonomyConfig(max_active_projects=3))
    project_id = engine.maybe_create_project()
    assert project_id is not None
    assert len(engine.active_projects()) == 1
    db.close()


def test_sleep_creates_report(tmp_path):
    db, memory = build(tmp_path)
    for i in range(5):
        memory.observe("journal", f"Idée importante {i}", "test", 0.6)
    cfg = MemoryConfig(database_path=str(tmp_path / "test.sqlite3"), sleep_min_interval_minutes=0)
    manager = SleepManager(db, memory, Notifier("Test"), cfg, "Luma")
    report = manager.run("test")
    assert report.processed == 5
    assert report.merged >= 0
    assert report.links_created >= 0
    row = db.one("SELECT * FROM sleep_sessions ORDER BY id DESC LIMIT 1")
    assert row["ended_at"] is not None
    db.close()


def test_intervention_threshold(tmp_path):
    db, _ = build(tmp_path)
    cfg = AgentConfig(intervention_cooldown_minutes=0, quiet_hours_start=0, quiet_hours_end=0)
    policy = InterventionPolicy(db, cfg)
    good = CandidateIntervention("help", "Besoin d'un choix", 0.8, 0.9, 0.9, 0.2)
    bad = CandidateIntervention("noise", "Message inutile", 0.1, 0.2, 0.1, 0.9)
    assert policy.can_interrupt(good, idle_seconds=120)
    assert not policy.can_interrupt(bad, idle_seconds=0)
    db.close()


def test_recall_prefers_relevant_memory(tmp_path):
    db, memory = build(tmp_path)
    memory.remember("semantic", "Cuisine", "Recette de pâtes carbonara", 0.4, 0.8, tags=["cuisine"])
    memory.remember("semantic", "NeuronForge", "Architecture neuronale récurrente expérimentale", 0.7, 0.9, tags=["ia"])
    result = memory.recall("architecture NeuronForge", limit=1)
    assert result[0]["title"] == "NeuronForge"
    db.close()


def test_project_is_not_duplicated(tmp_path):
    db, memory = build(tmp_path)
    for _ in range(6):
        memory.observe("work", "NeuronForge neurone architecture", "test", 0.5)
    engine = ProjectEngine(db, memory, AutonomyConfig(max_active_projects=3))
    first = engine.maybe_create_project()
    second = engine.maybe_create_project()
    assert first is not None
    assert second is None
    assert len(engine.active_projects()) == 1
    db.close()


def test_memory_persists_after_reopen(tmp_path):
    path = tmp_path / "persistent.sqlite3"
    db = Database(path)
    memory = MemorySystem(db, HeuristicLLM(), 20)
    memory.remember("explicit", "But", "Créer une IA locale", 0.95, 0.99)
    db.close()
    reopened = Database(path)
    row = reopened.one("SELECT title,content FROM memories")
    assert row["title"] == "But"
    assert "IA locale" in row["content"]
    reopened.close()


def test_dream_links_are_not_memories(tmp_path):
    db, memory = build(tmp_path)
    memory.remember("semantic", "A", "Test de neurone dynamique", 0.7, 0.8, tags=["neurone", "test"])
    memory.remember("semantic", "B", "Benchmark différent pour architecture", 0.7, 0.8, tags=["test", "benchmark"])
    links = memory.create_dream_links()
    assert links == 1
    assert db.one("SELECT relation FROM memory_links")["relation"] == "association"
    assert db.one("SELECT COUNT(*) AS n FROM memories")["n"] == 2
    db.close()
