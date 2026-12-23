"""LLM client (OpenAI-compatible) with a graceful unavailable mode."""
from __future__ import annotations

from typing import Any

import httpx

from ..config import settings


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self) -> None:
        self.api_key = settings.llm_api_key
        self.base_url = settings.llm_base_url.rstrip("/")
        self.model = settings.llm_model

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 1200,
    ) -> dict[str, Any]:
        if not self.available:
            raise LLMError("No LLM configured")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.2,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
                timeout=90,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM request failed: {exc}") from exc
        data = response.json()
        try:
            return data["choices"][0]["message"]
        except (KeyError, IndexError) as exc:
            raise LLMError("Malformed LLM response") from exc

    def complete(
        self,
        messages: list[dict[str, Any]],
        max_tokens: int = 1200,
    ) -> str:
        message = self.chat(messages, max_tokens=max_tokens)
        return message.get("content") or ""


llm = LLMClient()
