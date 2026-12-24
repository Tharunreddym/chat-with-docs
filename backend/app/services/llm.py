"""Talks to any language model with an OpenAI-compatible API, such as Groq, OpenAI or a local Ollama."""

import json
import logging
from collections.abc import AsyncIterator

import httpx

from app.core.config import Settings

log = logging.getLogger(__name__)


class ModelUnavailable(Exception):
    """The message is shown in the chat. Details go to the log only."""


class LanguageModel:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.name = settings.llm_model
        self.max_tokens = settings.llm_max_tokens
        self.http = httpx.AsyncClient(
            base_url=settings.llm_base_url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            timeout=httpx.Timeout(60, connect=10),
            transport=transport,
        )

    async def stream(self, messages: list[dict], max_tokens: int | None = None) -> AsyncIterator[str]:
        body = {
            "model": self.name,
            "messages": messages,
            "stream": True,
            "temperature": 0.2,
            "max_tokens": max_tokens or self.max_tokens,
        }
        try:
            async with self.http.stream("POST", "chat/completions", json=body) as response:
                if response.status_code != 200:
                    detail = (await response.aread()).decode(errors="replace")[:500]
                    log.error("Language model answered %s: %s", response.status_code, detail)
                    raise ModelUnavailable(_explain(response.status_code))
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        return
                    choices = json.loads(data).get("choices") or [{}]
                    if text := (choices[0].get("delta") or {}).get("content"):
                        yield text
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            log.error("Language model failed: %r", exc)
            raise ModelUnavailable("The language model did not answer. Try again in a moment.") from exc

    async def complete(self, messages: list[dict], max_tokens: int) -> str:
        return "".join([part async for part in self.stream(messages, max_tokens)]).strip()


def _explain(status: int) -> str:
    if status == 429:
        return "The language model is busy. Wait a minute and ask again."
    if status in (400, 401, 403, 404):
        return "The language model refused the request. The server's key or model name needs checking."
    return "The language model has a problem right now. Try again in a moment."
