from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any

from .config import LLMConfig
from .secrets import SecretStore


class LLMError(RuntimeError):
    pass


@dataclass(slots=True)
class LLMResult:
    text: str
    provider: str
    model: str
    latency_ms: int


class BaseLLM:
    provider_name = "unknown"
    model_name = "unknown"

    def complete(self, system: str, prompt: str) -> str:
        return self.complete_result(system, prompt).text

    def complete_result(self, system: str, prompt: str) -> LLMResult:
        started = time.monotonic()
        text = self._complete(system, prompt).strip()
        if not text:
            raise LLMError(f"{self.provider_name} a renvoyé une réponse vide.")
        return LLMResult(text, self.provider_name, self.model_name, int((time.monotonic() - started) * 1000))

    def _complete(self, system: str, prompt: str) -> str:
        raise NotImplementedError

    def available(self) -> bool:
        return True


def _safe_http_error(exc: urllib.error.HTTPError) -> str:
    try:
        body = exc.read(1200).decode("utf-8", errors="replace")
        data = json.loads(body)
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                return str(err.get("message") or err.get("type") or f"HTTP {exc.code}")
            if err:
                return str(err)
            if data.get("message"):
                return str(data["message"])
        return body[:500] or f"HTTP {exc.code}"
    except Exception:
        return f"HTTP {exc.code}"


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Luma-PC-Agent/0.4", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise LLMError(_safe_http_error(exc)) from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise LLMError(str(exc)) from exc


@dataclass(slots=True)
class OllamaLLM(BaseLLM):
    url: str
    model: str
    timeout: int = 90
    temperature: float = 0.4
    provider_name: str = field(init=False, default="ollama")
    _checked_at: float = field(init=False, default=0.0)
    _is_available: bool = field(init=False, default=False)

    def available(self) -> bool:
        current = time.monotonic()
        if current - self._checked_at < 8:
            return self._is_available
        self._checked_at = current
        try:
            req = urllib.request.Request(self.url.rstrip("/") + "/api/tags", headers={"User-Agent": "Luma-PC-Agent/0.4"})
            with urllib.request.urlopen(req, timeout=0.45) as resp:
                self._is_available = 200 <= getattr(resp, "status", 200) < 300
        except Exception:
            self._is_available = False
        return self._is_available

    @property
    def model_name(self) -> str:
        return self.model

    def _complete(self, system: str, prompt: str) -> str:
        data = _post_json(
            self.url.rstrip("/") + "/api/chat",
            {
                "model": self.model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "options": {"temperature": self.temperature},
            },
            {}, self.timeout,
        )
        return str(data.get("message", {}).get("content", ""))


@dataclass(slots=True)
class OpenAIResponsesLLM(BaseLLM):
    api_key: str
    model: str
    timeout: int
    temperature: float
    max_tokens: int
    provider_name: str = field(init=False, default="openai")

    @property
    def model_name(self) -> str:
        return self.model

    def available(self) -> bool:
        return bool(self.api_key and self.model)

    def _extract(self, data: dict[str, Any]) -> str:
        if data.get("output_text"):
            return str(data["output_text"])
        parts: list[str] = []
        for item in data.get("output", []) or []:
            for content in item.get("content", []) or []:
                text = content.get("text")
                if text:
                    parts.append(str(text))
        return "\n".join(parts)

    def _complete(self, system: str, prompt: str) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "instructions": system,
            "input": prompt,
            "max_output_tokens": self.max_tokens,
            "store": False,
            "temperature": self.temperature,
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            data = _post_json("https://api.openai.com/v1/responses", payload, headers, self.timeout)
        except LLMError as exc:
            # Some reasoning models reject temperature. Retry once without it.
            if "temperature" not in str(exc).lower():
                raise
            payload.pop("temperature", None)
            data = _post_json("https://api.openai.com/v1/responses", payload, headers, self.timeout)
        return self._extract(data)


@dataclass(slots=True)
class AnthropicLLM(BaseLLM):
    api_key: str
    model: str
    timeout: int
    temperature: float
    max_tokens: int
    provider_name: str = field(init=False, default="anthropic")

    @property
    def model_name(self) -> str:
        return self.model

    def available(self) -> bool:
        return bool(self.api_key and self.model)

    def _complete(self, system: str, prompt: str) -> str:
        # Recent Claude reasoning models can reject non-default sampling values.
        # Omitting temperature is the most compatible behavior across Claude generations.
        data = _post_json(
            "https://api.anthropic.com/v1/messages",
            {
                "model": self.model,
                "system": system,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": self.max_tokens,
            },
            {
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            self.timeout,
        )
        return "\n".join(str(x.get("text", "")) for x in data.get("content", []) if x.get("type") == "text")


@dataclass(slots=True)
class OpenAICompatibleLLM(BaseLLM):
    provider: str
    endpoint: str
    api_key: str
    model: str
    timeout: int
    temperature: float
    max_tokens: int
    extra_headers: dict[str, str] = field(default_factory=dict)
    requires_key: bool = True

    @property
    def provider_name(self) -> str:
        return self.provider

    @property
    def model_name(self) -> str:
        return self.model

    def available(self) -> bool:
        return bool(self.model and self.endpoint and (self.api_key or not self.requires_key))

    def _complete(self, system: str, prompt: str) -> str:
        headers = dict(self.extra_headers)
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": False,
        }
        try:
            data = _post_json(self.endpoint, payload, headers, self.timeout)
        except LLMError as first:
            message = str(first).lower()
            changed = False
            # Reasoning models from several compatible providers reject temperature.
            if "temperature" in message:
                payload.pop("temperature", None)
                changed = True
            # Some APIs renamed max_tokens to max_completion_tokens.
            if "max_tokens" in message or "max tokens" in message:
                payload["max_completion_tokens"] = payload.pop("max_tokens")
                changed = True
            if not changed:
                raise
            data = _post_json(self.endpoint, payload, headers, self.timeout)
        choices = data.get("choices", []) or []
        if not choices:
            return ""
        content = choices[0].get("message", {}).get("content", "")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "\n".join(str(x.get("text", "")) for x in content if isinstance(x, dict))
        return str(content)


class HeuristicLLM(BaseLLM):
    """Deterministic fallback that keeps memory and chat usable without a model."""

    provider_name = "heuristic"
    model_name = "built-in"
    STOPWORDS = {
        "avec", "dans", "pour", "mais", "donc", "cette", "comme", "plus", "tout",
        "faire", "fait", "être", "avoir", "des", "les", "une", "que", "qui", "sur",
        "the", "and", "that", "this", "from", "your", "you", "are", "was", "were",
    }

    def _complete(self, system: str, prompt: str) -> str:
        text = re.sub(r"\s+", " ", prompt).strip()
        words = re.findall(r"[A-Za-zÀ-ÿ0-9_-]{3,}", text.lower())
        freq: dict[str, int] = {}
        for word in words:
            if word not in self.STOPWORDS:
                freq[word] = freq.get(word, 0) + 1
        topics = [w for w, _ in sorted(freq.items(), key=lambda x: (-x[1], x[0]))[:5]]
        topic_text = ", ".join(topics) if topics else "activité générale"
        if "JSON" in system.upper() or "json" in prompt.lower():
            return json.dumps({
                "summary": f"Activité centrée sur {topic_text}.",
                "importance": min(0.9, 0.35 + 0.05 * len(topics)),
                "tags": topics,
                "unresolved": [],
            }, ensure_ascii=False)
        return f"Je fonctionne actuellement sans grand modèle. J’ai retenu que le sujet principal concerne {topic_text}."


class RouterLLM(BaseLLM):
    provider_name = "router"
    model_name = "automatic"

    def __init__(self, providers: dict[str, BaseLLM], order: list[str], retry_count: int = 1):
        self.providers = providers
        self.order = list(dict.fromkeys(order + ["heuristic"]))
        self.retry_count = max(0, retry_count)
        self.preferred: str | None = None
        self.failures: dict[str, tuple[float, str]] = {}
        self.last_result: LLMResult | None = None

    def available_names(self) -> list[str]:
        return [name for name in self.order if name in self.providers and self.providers[name].available()]

    def _complete(self, system: str, prompt: str) -> str:
        return self.complete_result(system, prompt).text

    def complete_result(self, system: str, prompt: str) -> LLMResult:
        names = self.available_names()
        if self.preferred in names:
            names.remove(self.preferred)
            names.insert(0, self.preferred)
        errors: list[str] = []
        for name in names:
            recent = self.failures.get(name)
            if recent and name != "heuristic" and time.monotonic() - recent[0] < 60:
                continue
            provider = self.providers[name]
            for attempt in range(self.retry_count + 1):
                try:
                    result = provider.complete_result(system, prompt)
                    self.preferred = name
                    self.last_result = result
                    self.failures.pop(name, None)
                    return result
                except LLMError as exc:
                    errors.append(f"{name}: {exc}")
                    if attempt < self.retry_count:
                        time.sleep(0.35 * (attempt + 1))
            self.failures[name] = (time.monotonic(), errors[-1])
        raise LLMError("Aucun fournisseur disponible. " + " | ".join(errors[-4:]))

    def test_provider(self, name: str) -> LLMResult:
        provider = self.providers.get(name)
        if provider is None or not provider.available():
            raise LLMError(f"{name} n'est pas configuré.")
        return provider.complete_result("Réponds exactement par OK.", "Test de connexion. Réponds uniquement OK.")


def _custom_endpoint(base_url: str) -> str:
    value = base_url.rstrip("/")
    if not value:
        return ""
    if value.endswith("/chat/completions"):
        return value
    if value.endswith("/v1"):
        return value + "/chat/completions"
    return value + "/v1/chat/completions"


def build_llm(cfg: LLMConfig, secrets: SecretStore | None = None, *, background: bool = False) -> RouterLLM:
    secrets = secrets or SecretStore()
    providers: dict[str, BaseLLM] = {
        "heuristic": HeuristicLLM(),
        "ollama": OllamaLLM(cfg.ollama_url, cfg.ollama_model, cfg.timeout_seconds, cfg.temperature),
        "openai": OpenAIResponsesLLM(secrets.get("openai"), cfg.openai_model, cfg.timeout_seconds, cfg.temperature, cfg.max_tokens),
        "anthropic": AnthropicLLM(secrets.get("anthropic"), cfg.anthropic_model, cfg.timeout_seconds, cfg.temperature, cfg.max_tokens),
        "gemini": OpenAICompatibleLLM(
            "gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            secrets.get("gemini"), cfg.gemini_model, cfg.timeout_seconds, cfg.temperature, cfg.max_tokens,
        ),
        "openrouter": OpenAICompatibleLLM(
            "openrouter", "https://openrouter.ai/api/v1/chat/completions",
            secrets.get("openrouter"), cfg.openrouter_model, cfg.timeout_seconds, cfg.temperature, cfg.max_tokens,
            {"X-OpenRouter-Title": "Luma PC Agent"},
        ),
        "groq": OpenAICompatibleLLM(
            "groq", "https://api.groq.com/openai/v1/chat/completions",
            secrets.get("groq"), cfg.groq_model, cfg.timeout_seconds, cfg.temperature, cfg.max_tokens,
        ),
        "mistral": OpenAICompatibleLLM(
            "mistral", "https://api.mistral.ai/v1/chat/completions",
            secrets.get("mistral"), cfg.mistral_model, cfg.timeout_seconds, cfg.temperature, cfg.max_tokens,
        ),
        "deepseek": OpenAICompatibleLLM(
            "deepseek", "https://api.deepseek.com/chat/completions",
            secrets.get("deepseek"), cfg.deepseek_model, cfg.timeout_seconds, cfg.temperature, cfg.max_tokens,
        ),
        "custom": OpenAICompatibleLLM(
            "custom", _custom_endpoint(cfg.custom_base_url),
            secrets.get("custom", cfg.custom_api_key_env), cfg.custom_model,
            cfg.timeout_seconds, cfg.temperature, cfg.max_tokens, requires_key=False,
        ),
    }
    if cfg.provider.lower() == "auto":
        order = list(cfg.fallback_order)
    else:
        order = [cfg.provider.lower()] + [x for x in cfg.fallback_order if x != cfg.provider.lower()]
    if background and not cfg.allow_cloud_background:
        # Background consolidation and autonomous projects stay local/free by default.
        order = [name for name in order if name in {"ollama", "heuristic"}]
        if "ollama" not in order:
            order.insert(0, "ollama")
        if "heuristic" not in order:
            order.append("heuristic")
    return RouterLLM(providers, order, cfg.retry_count)


def _get_json(url: str, headers: dict[str, str], timeout: int) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "Luma-PC-Agent/0.4", **headers},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise LLMError(_safe_http_error(exc)) from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise LLMError(str(exc)) from exc


def list_provider_models(cfg: LLMConfig, secrets: SecretStore, provider: str) -> list[str]:
    """Return model IDs from the provider when a models endpoint is available."""
    provider = provider.lower()
    timeout = min(20, cfg.timeout_seconds)
    if provider == "ollama":
        data = _get_json(cfg.ollama_url.rstrip("/") + "/api/tags", {}, timeout)
        return sorted({str(x.get("name", "")) for x in data.get("models", []) if x.get("name")})

    endpoints = {
        "openai": "https://api.openai.com/v1/models",
        "anthropic": "https://api.anthropic.com/v1/models",
        "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/models",
        "openrouter": "https://openrouter.ai/api/v1/models",
        "groq": "https://api.groq.com/openai/v1/models",
        "mistral": "https://api.mistral.ai/v1/models",
        "deepseek": "https://api.deepseek.com/models",
    }
    if provider == "custom":
        base = cfg.custom_base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            base = base[: -len("/chat/completions")]
        elif not base.endswith("/v1"):
            base += "/v1"
        endpoint = base + "/models" if base else ""
        key = secrets.get("custom", cfg.custom_api_key_env)
    else:
        endpoint = endpoints.get(provider, "")
        key = secrets.get(provider)
    if not endpoint:
        raise LLMError("Ce fournisseur ne propose pas d’endpoint de liste configuré.")
    if not key and provider != "custom":
        raise LLMError("Ajoute d’abord la clé API de ce fournisseur.")
    if provider == "anthropic":
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    else:
        headers = {"Authorization": f"Bearer {key}"} if key else {}
    data = _get_json(endpoint, headers, timeout)
    items = data.get("data", data.get("models", []))
    models: set[str] = set()
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                model_id = item.get("id") or item.get("name") or item.get("model")
                if model_id:
                    models.add(str(model_id).removeprefix("models/"))
            elif isinstance(item, str):
                models.add(item)
    return sorted(models, key=str.lower)
