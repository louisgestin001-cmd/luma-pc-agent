from __future__ import annotations

from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading

from luma_agent.config import Config, LLMConfig, load_config, save_config
from luma_agent.core import LumaCore
from luma_agent.db import Database
from luma_agent.dialogue import DialogueEngine
from luma_agent.llm import BaseLLM, HeuristicLLM, LLMError, RouterLLM, build_llm
from luma_agent.memory import MemorySystem
from luma_agent.observer import ActivityObserver
from luma_agent.projects import ProjectEngine
from luma_agent.secrets import SecretStore


class FailingLLM(BaseLLM):
    provider_name = "broken"
    model_name = "broken-model"

    def _complete(self, system: str, prompt: str) -> str:
        raise LLMError("panne simulée")


class WorkingLLM(BaseLLM):
    provider_name = "working"
    model_name = "working-model"

    def _complete(self, system: str, prompt: str) -> str:
        return "réponse de secours"


def test_config_roundtrip(tmp_path: Path):
    cfg = Config()
    cfg.agent.owner_name = "Louis"
    cfg.llm.provider = "openrouter"
    cfg.llm.fallback_order = ["openrouter", "ollama", "heuristic"]
    cfg.privacy.watch_directories = [str(tmp_path / "projets")]
    path = save_config(cfg, tmp_path / "config.toml")

    loaded = load_config(path)
    assert loaded.agent.owner_name == "Louis"
    assert loaded.llm.provider == "openrouter"
    assert loaded.llm.fallback_order[-1] == "heuristic"
    assert loaded.privacy.watch_directories == [str(tmp_path / "projets")]


def test_secret_store_roundtrip_and_mask(tmp_path: Path, monkeypatch):
    for env_name in [
        "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY",
        "GROQ_API_KEY", "MISTRAL_API_KEY", "DEEPSEEK_API_KEY", "CUSTOM_LLM_API_KEY",
    ]:
        monkeypatch.delenv(env_name, raising=False)
    store = SecretStore(tmp_path / "secrets.bin")
    fake_key = "sk-test-" + "abcdefghijklmnopqrstuvwxyz"
    store.set("openai", fake_key)
    assert store.get("openai") == fake_key
    masked = store.masked("openai")
    assert "abcdefghijklmnopqrstuvwxyz" not in masked
    assert masked.startswith("sk-t")
    store.set("openai", "")
    assert store.get("openai") == ""


def test_environment_key_has_priority(tmp_path: Path, monkeypatch):
    store = SecretStore(tmp_path / "secrets.bin")
    store.set("openai", "local-value")
    monkeypatch.setenv("OPENAI_API_KEY", "environment-value")
    assert store.get("openai") == "environment-value"


def test_router_falls_back_after_provider_failure():
    router = RouterLLM(
        {"broken": FailingLLM(), "working": WorkingLLM(), "heuristic": HeuristicLLM()},
        ["broken", "working", "heuristic"],
        retry_count=0,
    )
    result = router.complete_result("système", "bonjour")
    assert result.provider == "working"
    assert result.text == "réponse de secours"
    assert "broken" in router.failures


def test_transient_window_noise_is_not_promoted(tmp_path: Path):
    db = Database(tmp_path / "memory.sqlite3")
    memory = MemorySystem(db, HeuristicLLM(), 20)
    memory.observe("active_window", "Fenêtre active: Calculatrice", "desktop", 0.08)
    result = memory.consolidate()
    assert result["processed"] == 1
    assert result["created"] == 0
    assert result["discarded_noise"] == 1
    assert db.one("SELECT COUNT(*) AS n FROM memories")["n"] == 0
    db.close()


def test_explicit_memory_cannot_be_archived(tmp_path: Path):
    db = Database(tmp_path / "memory.sqlite3")
    memory = MemorySystem(db, HeuristicLLM(), 20)
    explicit_id = memory.remember("explicit", "Règle", "Toujours demander avant suppression", 1.0, 0.99)
    semantic_id = memory.remember("semantic", "Sujet", "Une déduction modifiable", 0.3, 0.6)
    assert not memory.archive_memory(explicit_id)
    assert memory.archive_memory(semantic_id)
    assert db.one("SELECT archived FROM memories WHERE id=?", (explicit_id,))["archived"] == 0
    assert db.one("SELECT archived FROM memories WHERE id=?", (semantic_id,))["archived"] == 1
    db.close()


def test_observer_redacts_common_secret_formats():
    fake_openai = "sk-" + "abcdefghijklmnopqrstuvwxyz"
    fake_google = "AI" + "zaabcdefghijklmnopqrstuvwxyz1234"
    text = f"api_key=abc123 password:monsecret {fake_openai} {fake_google}"
    redacted = ActivityObserver._redact(text)
    assert "abc123" not in redacted
    assert "monsecret" not in redacted
    assert fake_openai not in redacted
    assert fake_google not in redacted


def test_project_guidance_clears_waiting_state(tmp_path: Path):
    db = Database(tmp_path / "project.sqlite3")
    memory = MemorySystem(db, HeuristicLLM(), 20)
    engine = ProjectEngine(db, memory, Config().autonomy)
    project_id = engine.create_project("Test", "Valider le moteur", "Demander une cible", origin="test")
    db.execute("UPDATE projects SET status='waiting',waiting_for='Quelle cible ?' WHERE id=?", (project_id,))
    assert engine.apply_guidance(project_id, "Utilise un benchmark local")
    row = db.one("SELECT status,waiting_for,next_step FROM projects WHERE id=?", (project_id,))
    assert row["status"] == "active"
    assert row["waiting_for"] is None
    assert "benchmark local" in row["next_step"]
    db.close()


def test_dialogue_is_logged_with_provider_metadata(tmp_path: Path):
    db = Database(tmp_path / "dialogue.sqlite3")
    memory = MemorySystem(db, HeuristicLLM(), 20)
    router = RouterLLM({"heuristic": HeuristicLLM()}, ["heuristic"], retry_count=0)
    cfg = Config()
    dialogue = DialogueEngine(db, memory, router, cfg)
    answer = dialogue.reply("Je travaille sur NeuronForge")
    assert answer
    rows = db.query("SELECT role,provider,model FROM conversations ORDER BY id")
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert rows[-1]["provider"] == "heuristic"
    assert db.one("SELECT success FROM llm_calls ORDER BY id DESC LIMIT 1")["success"] == 1
    db.close()


def test_background_router_is_local_by_default(tmp_path: Path):
    cfg = LLMConfig(provider="openai", allow_cloud_background=False)
    router = build_llm(cfg, SecretStore(tmp_path / "secrets.bin"), background=True)
    assert router.order == ["ollama", "heuristic"]


def test_background_router_can_use_cloud_when_explicitly_enabled(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    cfg = LLMConfig(provider="openai", fallback_order=["openai", "ollama", "heuristic"], allow_cloud_background=True)
    router = build_llm(cfg, SecretStore(tmp_path / "secrets.bin"), background=True)
    assert router.order[:2] == ["openai", "ollama"]


def test_core_reloads_provider_and_privacy_without_reopen(tmp_path: Path):
    cfg = Config()
    cfg.memory.database_path = "data/test.sqlite3"
    cfg.agent.name = "Luma"
    path = save_config(cfg, tmp_path / "config.toml")
    core = LumaCore(path)
    try:
        changed = load_config(path)
        changed.agent.name = "Nova"
        changed.privacy.paused = True
        changed.llm.provider = "heuristic"
        save_config(changed, path)
        core.reload_configuration()
        assert core.cfg.agent.name == "Nova"
        assert core.observer.cfg.paused is True
        assert core.llm.order[0] == "heuristic"
    finally:
        core.close()


def test_project_engine_ignores_owner_name_as_topic(tmp_path: Path):
    db = Database(tmp_path / "owner.sqlite3")
    memory = MemorySystem(db, HeuristicLLM(), 20)
    for text in [
        "Louis travaille sur NeuronForge",
        "Louis teste NeuronForge",
        "Louis améliore NeuronForge",
        "Louis relance NeuronForge",
        "Louis documente NeuronForge",
    ]:
        memory.observe("work", text, "test", 0.5)
    engine = ProjectEngine(db, memory, Config().autonomy, owner_name="Louis")
    project_id = engine.maybe_create_project()
    assert project_id is not None
    title = db.one("SELECT title FROM projects WHERE id=?", (project_id,))["title"]
    assert "NeuronForge" in title
    assert "Louis" not in title
    db.close()


def test_custom_openai_compatible_server_does_not_require_key(tmp_path: Path):
    cfg = LLMConfig(
        provider="custom",
        custom_base_url="http://127.0.0.1:1234/v1",
        custom_model="local-model",
    )
    router = build_llm(cfg, SecretStore(tmp_path / "secrets.bin"))
    assert "custom" in router.available_names()


def test_natural_memory_request_creates_explicit_memory(tmp_path: Path):
    db = Database(tmp_path / "natural-memory.sqlite3")
    memory = MemorySystem(db, HeuristicLLM(), 20)
    router = RouterLLM({"heuristic": HeuristicLLM()}, ["heuristic"], retry_count=0)
    dialogue = DialogueEngine(db, memory, router, Config())
    answer = dialogue.reply("Souviens-toi que mon projet principal est NeuronForge")
    row = db.one("SELECT memory_type,content,confidence FROM memories ORDER BY id DESC LIMIT 1")
    assert row["memory_type"] == "explicit"
    assert "NeuronForge" in row["content"]
    assert row["confidence"] == 0.99
    assert "enregistré" in answer.lower()
    db.close()


def test_preference_command_is_explicit_in_gui_dialogue(tmp_path: Path):
    db = Database(tmp_path / "preference-dialogue.sqlite3")
    memory = MemorySystem(db, HeuristicLLM(), 20)
    router = RouterLLM({"heuristic": HeuristicLLM()}, ["heuristic"], retry_count=0)
    dialogue = DialogueEngine(db, memory, router, Config())
    dialogue.reply("/prefer style | direct et sans blabla")
    row = db.one("SELECT value,confidence FROM preferences WHERE key='style'")
    assert row["value"] == "direct et sans blabla"
    assert row["confidence"] >= 0.9
    db.close()


def test_custom_provider_end_to_end_against_local_stub(tmp_path: Path):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            assert body["model"] == "local-model"
            payload = json.dumps({"choices": [{"message": {"content": "bonjour depuis le serveur local"}}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        cfg = LLMConfig(
            provider="custom",
            fallback_order=["custom", "heuristic"],
            custom_base_url=f"http://127.0.0.1:{server.server_port}/v1",
            custom_model="local-model",
            timeout_seconds=3,
        )
        router = build_llm(cfg, SecretStore(tmp_path / "secrets.bin"))
        result = router.complete_result("système", "salut")
        assert result.provider == "custom"
        assert result.text == "bonjour depuis le serveur local"
    finally:
        server.shutdown()
        server.server_close()
