"""Multi-provider LLM client.

Any OpenAI-compatible provider works. The catalog below lists keyless public
endpoints (no API key needed), free/free-tier providers that use a key, and a
local Ollama server. Keys come from environment variables or from the settings
saved in the local database (TenderDesk is a local-first app).

Keyless providers:
    OVHcloud AI Endpoints, Kilo Gateway, GrexLabs, BlockRun, Pollinations,
    OpenCode Zen, AI Horde (public anonymous key) and Ollama (local).
Key-based providers:
    OpenRouter, Groq, Google Gemini, Mistral, Cerebras, Together, Hugging Face,
    DeepSeek and OpenAI / any custom OpenAI-compatible endpoint.

Environment variables:
    OPENROUTER_API_KEY, GROQ_API_KEY, GEMINI_API_KEY, MISTRAL_API_KEY,
    CEREBRAS_API_KEY, TOGETHER_API_KEY, HF_TOKEN, DEEPSEEK_API_KEY, OPENAI_API_KEY
    POLLINATIONS_API_KEY, OPENCODE_API_KEY, AIHORDE_API_KEY  (optional for keyless)
    LLM_API_KEY / LLM_BASE_URL / LLM_MODEL      (custom OpenAI-compatible)
    OLLAMA_BASE_URL                            (default http://localhost:11434/v1)
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx

from ..config import settings as app_settings
from ..models import Setting


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    base_url: str
    env_key: str
    models: tuple[str, ...]
    docs_url: str = ""
    local: bool = False
    note: str = ""
    keyless: bool = False
    default_key: str = ""


PROVIDERS: tuple[Provider, ...] = (
    # --- keyless public endpoints (no API key required) --------------------
    Provider(
        "ovh",
        "OVHcloud AI Endpoints",
        "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
        "",
        (
            "DeepSeek-V4.1-Flash-1017",
            "Qwen3.5-397B-A17B",
            "Meta-Llama-3_3-70B-Instruct",
            "Mistral-Small-3.2-24B-Instruct-2506",
            "gpt-oss-120b",
            "Qwen3.6-27B",
        ),
        "https://endpoints.ai.cloud.ovh.net",
        keyless=True,
        note=(
            "No API key. Anonymous tier allows about 2 requests/minute per model per IP, "
            "so spread requests across models if one is busy. Includes DeepSeek V4.1 Flash."
        ),
    ),
    Provider(
        "kilo",
        "Kilo Gateway",
        "https://ai-gateway.kilo.ai/api/v1",
        "",
        (
            "kilo-auto/free",
            "upstage/solar-mini-4-5-free",
            "nvidia/nemotron-3.5-lightning:free",
            "nvidia/nemotron-3.5-super-vl:free",
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "prime-intellect/intellect-4:free",
            "scaledown/toolcall:free",
        ),
        "https://kilo.ai/gateway",
        keyless=True,
        note=(
            "No API key. Free routes work anonymously (about 200 requests/hour per IP); "
            "kilo-auto/free picks an available free model. Supports tool calling."
        ),
    ),
    Provider(
        "grexlabs",
        "GrexLabs",
        "https://www.grexlabs.in/api/v1",
        "",
        (
            "auto:free",
            "deepseek/deepseek-v4:free",
            "deepseek/deepseek-r2:free",
            "zhipu/glm-5.3:free",
            "moonshotai/kimi-k4:free",
            "meta/llama-4-maverick:free",
        ),
        "https://www.grexlabs.in/docs",
        keyless=True,
        note=(
            "No API key. Keyless :free routes including DeepSeek V4; auto:free routes across "
            "the free pool. Shared capacity can occasionally return 503 - retry."
        ),
    ),
    Provider(
        "blockrun",
        "BlockRun",
        "https://blockrun.ai/api/v1",
        "",
        (
            "nvidia/nemotron-3.5-lightning",
            "nvidia/nemotron-3-ultra-550b",
            "nvidia/nemotron-3-super-120b",
            "nvidia/nemotron-3.5-bolt",
            "poolside/laguna-xs-2.1",
            "nvidia/minimax-m3.1-flash",
            "stepfun/step-5-preview",
        ),
        "https://blockrun.ai/docs/api-reference/rate-limits",
        keyless=True,
        note=(
            "No API key for free models (about 10 requests/minute and 100/hour per IP). "
            "Supports tool calling; free routes may redirect to another free model."
        ),
    ),
    Provider(
        "pollinations",
        "Pollinations",
        "https://text.pollinations.ai/openai",
        "POLLINATIONS_API_KEY",
        ("openai-fast",),
        "https://pollinations.ai",
        keyless=True,
        note=(
            "No API key via the legacy endpoint; anonymous limit is 1 reply every 45 seconds "
            "per network. An optional key lifts the limit."
        ),
    ),
    Provider(
        "opencode",
        "OpenCode Zen",
        "https://opencode.ai/zen/v1",
        "OPENCODE_API_KEY",
        (
            "deepseek-v4.1-flash-free",
            "mimo-v2.6-flash-free",
            "nemotron-3.5-lightning-free",
            "nemotron-3.5-super-vl-free",
            "muse-ember-1.1-free",
            "flint-v1.1-free",
        ),
        "https://opencode.ai/zen",
        keyless=True,
        note=(
            "No API key for the promotional free models (DeepSeek V4.1 Flash, MiMo, Nemotron). "
            "Free usage limits can be reached quickly; an optional key may help."
        ),
    ),
    Provider(
        "aihorde",
        "AI Horde",
        "https://oai.aihorde.net/v1",
        "AIHORDE_API_KEY",
        (
            "koboldcpp/Llama-3.2-3B-Instruct",
            "Qwen/Qwen3.8-Flash-Next",
            "Qwen/Qwen4-35B-A3B",
            "lmstudio/devstral-small-2-24b-instruct-2512",
        ),
        "https://aihorde.net",
        keyless=True,
        default_key="0000000000",
        note=(
            "No account needed: uses the public anonymous key 0000000000 (optional free key "
            "raises priority). Volunteer queue, so replies are slow; tool calls may be ignored."
        ),
    ),
    Provider(
        "ollama",
        "Ollama (local)",
        "http://localhost:11434/v1",
        "",
        ("llama3.2", "qwen2.5:7b", "mistral"),
        "https://ollama.com",
        local=True,
        keyless=True,
        note="Runs on your machine, completely free and private.",
    ),
    # --- free tiers / providers that need an API key -----------------------
    Provider(
        "openrouter",
        "OpenRouter",
        "https://openrouter.ai/api/v1",
        "OPENROUTER_API_KEY",
        (
            "meta-llama/llama-3.3-70b-instruct:free",
            "qwen/qwen-2.5-72b-instruct:free",
            "deepseek/deepseek-r1:free",
            "google/gemma-3-27b-it:free",
        ),
        "https://openrouter.ai/models?max_price=0",
        note="Many models are free with a :free suffix (free account key required).",
    ),
    Provider(
        "groq",
        "Groq",
        "https://api.groq.com/openai/v1",
        "GROQ_API_KEY",
        ("llama-3.3-70b-versatile", "llama-3.1-8b-instant"),
        "https://console.groq.com/keys",
        note="Generous free tier, very fast.",
    ),
    Provider(
        "gemini",
        "Google Gemini",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "GEMINI_API_KEY",
        ("gemini-2.0-flash", "gemini-1.5-flash"),
        "https://aistudio.google.com/apikey",
        note="Free tier with a Google AI Studio key.",
    ),
    Provider(
        "mistral",
        "Mistral",
        "https://api.mistral.ai/v1",
        "MISTRAL_API_KEY",
        ("mistral-small-latest", "open-mistral-nemo"),
        "https://console.mistral.ai/api-keys",
        note="Free experiment tier.",
    ),
    Provider(
        "cerebras",
        "Cerebras",
        "https://api.cerebras.ai/v1",
        "CEREBRAS_API_KEY",
        ("llama-3.3-70b", "llama3.1-8b"),
        "https://cloud.cerebras.ai",
        note="Free tier, extremely fast inference.",
    ),
    Provider(
        "together",
        "Together AI",
        "https://api.together.xyz/v1",
        "TOGETHER_API_KEY",
        ("meta-llama/Llama-3.3-70B-Instruct-Turbo-Free",),
        "https://api.together.ai/settings/api-keys",
        note="Some models are free.",
    ),
    Provider(
        "huggingface",
        "Hugging Face",
        "https://router.huggingface.co/v1",
        "HF_TOKEN",
        ("meta-llama/Llama-3.1-8B-Instruct", "Qwen/Qwen2.5-7B-Instruct"),
        "https://huggingface.co/settings/tokens",
        note="Free inference credits with a HF token.",
    ),
    Provider(
        "deepseek",
        "DeepSeek (API key)",
        "https://api.deepseek.com/v1",
        "DEEPSEEK_API_KEY",
        ("deepseek-chat", "deepseek-reasoner"),
        "https://platform.deepseek.com/api_keys",
        note=(
            "Official DeepSeek API (requires a key). For keyless DeepSeek use "
            "OVHcloud AI Endpoints, GrexLabs or OpenCode Zen."
        ),
    ),
    Provider(
        "openai",
        "OpenAI / compatible",
        "https://api.openai.com/v1",
        "OPENAI_API_KEY",
        ("gpt-4o-mini",),
        "https://platform.openai.com/api-keys",
        note="Any OpenAI-compatible endpoint can be used with a custom model id.",
    ),
)

PROVIDER_MAP: dict[str, Provider] = {provider.id: provider for provider in PROVIDERS}
SETTING_PROVIDER = "ai_provider"
SETTING_MODEL = "ai_model"
SETTING_KEY = "ai_api_key"


class LLMError(RuntimeError):
    pass


class LLMClient:
    """Process-wide active assistant configuration (one portal instance)."""

    def __init__(self) -> None:
        self.provider = "guided"
        self.model = ""
        self.api_key = ""
        self.base_url = ""

    @property
    def available(self) -> bool:
        provider = PROVIDER_MAP.get(self.provider)
        if provider is None or not self.base_url:
            return False
        return bool(self.api_key) or provider.keyless or provider.local

    # -- configuration ------------------------------------------------------
    def apply(self, provider_id: str, model: str = "", api_key: str = "") -> None:
        provider = PROVIDER_MAP.get(provider_id or "")
        if provider is None:
            self.provider = "guided"
            self.model = ""
            self.api_key = ""
            self.base_url = ""
            return
        self.provider = provider.id
        self.model = model or provider.models[0]
        env_key = os.environ.get(provider.env_key, "") if provider.env_key else ""
        if provider.id == "openai" and not env_key:
            env_key = app_settings.llm_api_key
        self.api_key = api_key or env_key or provider.default_key
        self.base_url = (provider.base_url or app_settings.llm_base_url).rstrip("/")
        if provider.id == "ollama":
            self.base_url = os.environ.get("OLLAMA_BASE_URL", self.base_url).rstrip("/")
        if provider.id == "openai" and app_settings.llm_base_url != "https://api.openai.com/v1":
            self.base_url = app_settings.llm_base_url.rstrip("/")

    def load_from_db(self, db) -> None:
        rows = {
            row.key: row.value
            for row in db.query(Setting)
            .filter(Setting.key.in_([SETTING_PROVIDER, SETTING_MODEL, SETTING_KEY]))
            .all()
        }
        self.apply(rows.get(SETTING_PROVIDER, "guided"), rows.get(SETTING_MODEL, ""), rows.get(SETTING_KEY, ""))

    # -- inference ----------------------------------------------------------
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 1200,
    ) -> dict[str, Any]:
        if not self.available:
            raise LLMError("No LLM provider is configured")
        provider = PROVIDER_MAP[self.provider]
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.2,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=90,
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"{provider.label} request failed: {exc}") from exc
        if response.status_code >= 400:
            detail = ""
            try:
                data = response.json()
                error = data.get("error") if isinstance(data, dict) else None
                if isinstance(error, dict):
                    detail = str(error.get("message") or "")
                elif error:
                    detail = str(error)
                if not detail and isinstance(data, dict):
                    detail = str(data.get("message") or data.get("detail") or "")
            except ValueError:
                detail = response.text[:200]
            if not detail:
                detail = response.reason_phrase
            raise LLMError(f"{provider.label} request failed ({response.status_code}): {detail}")
        try:
            data = response.json()
            return data["choices"][0]["message"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("Malformed LLM response") from exc

    def complete(self, messages: list[dict[str, Any]], max_tokens: int = 1200) -> str:
        message = self.chat(messages, max_tokens=max_tokens)
        return message.get("content") or ""

    # -- API helpers --------------------------------------------------------
    def snapshot(self) -> dict:
        provider = PROVIDER_MAP.get(self.provider)
        default_key = provider.default_key if provider else ""
        return {
            "provider": self.provider,
            "label": provider.label if provider else "Guided (no LLM)",
            "model": self.model,
            "has_key": bool(self.api_key and self.api_key != default_key),
            "keyless": bool(provider and (provider.keyless or provider.local)),
            "mode": "llm" if self.available else "guided",
        }


llm = LLMClient()


def _saved(db) -> dict[str, str]:
    return {row.key: row.value for row in db.query(Setting).all()}


def provider_catalog(db) -> list[dict]:
    saved = _saved(db)
    saved_key = saved.get(SETTING_KEY, "")
    saved_provider = saved.get(SETTING_PROVIDER, "")
    catalog = []
    for provider in PROVIDERS:
        env_key = bool(os.environ.get(provider.env_key)) if provider.env_key else False
        configured = (
            provider.local
            or provider.keyless
            or env_key
            or bool(saved_key and saved_provider == provider.id)
        )
        catalog.append(
            {
                "id": provider.id,
                "label": provider.label,
                "configured": configured,
                "local": provider.local,
                "keyless": provider.keyless or provider.local,
                "models": list(provider.models),
                "docs_url": provider.docs_url,
                "note": provider.note,
            }
        )
    return catalog


def save_settings(db, provider_id: str, model: str = "", api_key: str | None = None) -> dict:
    if provider_id not in {"guided", *PROVIDER_MAP}:
        provider_id = "guided"
    previous = {
        row.key: row.value
        for row in db.query(Setting)
        .filter(Setting.key.in_([SETTING_PROVIDER, SETTING_KEY]))
        .all()
    }
    previous_provider = previous.get(SETTING_PROVIDER, "guided")
    provider = PROVIDER_MAP.get(provider_id)
    values = {
        SETTING_PROVIDER: provider_id,
        SETTING_MODEL: model or (provider.models[0] if provider else ""),
    }
    if api_key is None and provider_id != previous_provider:
        # Switching providers must not carry the previous provider's key along.
        api_key = ""
    if api_key is not None:
        values[SETTING_KEY] = api_key
    for key, value in values.items():
        row = db.get(Setting, key)
        if row is None:
            db.add(Setting(key=key, value=value))
        else:
            row.value = value
    db.commit()
    llm.load_from_db(db)
    return llm.snapshot()
