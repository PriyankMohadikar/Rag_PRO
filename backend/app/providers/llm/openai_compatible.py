import json
import time
from collections.abc import AsyncIterator

import httpx

from .base import Completion, Message, ProviderError

DEFAULT_COOLDOWN_S = 20.0
MAX_COOLDOWN_S = 3600.0


class OpenAICompatibleModel:
    """One model behind an OpenAI-style chat endpoint. Groq, OpenRouter and Gemini all offer one."""

    def __init__(self, name: str, base_url: str, api_key: str, model: str, client: httpx.AsyncClient,
                 timeout_s: float, extra: dict | None = None):
        self.name = name
        self._url = f"{base_url}/chat/completions"
        self._api_key = api_key
        self._model = model
        self._client = client
        self._timeout_s = timeout_s
        self._extra = extra or {}
        self._cooldown_until = 0.0

    @property
    def available(self) -> bool:
        """False while rate-limited, so a used-up daily quota costs one failed request and not one per question."""
        return bool(self._api_key) and time.monotonic() >= self._cooldown_until

    async def complete(self, messages: list[Message], *, max_tokens: int) -> Completion:
        try:
            response = await self._client.post(
                self._url, json=self._body(messages, max_tokens), headers=self._headers, timeout=self._timeout_s)
        except httpx.HTTPError as error:
            raise ProviderError(f"{self.name}: {type(error).__name__}") from error
        self._check(response)
        try:
            data = response.json()
            text = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise ProviderError(f"{self.name}: unexpected response") from error
        return self._completion(text, data.get("usage"))

    async def stream(self, messages: list[Message], *, max_tokens: int) -> AsyncIterator[str | Completion]:
        body = self._body(messages, max_tokens) | {"stream": True, "stream_options": {"include_usage": True}}
        text = ""
        usage = None
        try:
            async with self._client.stream("POST", self._url, json=body, headers=self._headers, timeout=self._timeout_s) as response:
                if response.status_code >= 400:
                    await response.aread()
                self._check(response)
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue  # Blank lines and keep-alive comments.
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    data = json.loads(payload)
                    if data.get("error"):
                        raise ProviderError(f"{self.name}: failed while writing: {str(data['error'])[:200]}")
                    # Groq puts the token count in a field of its own.
                    usage = data.get("usage") or (data.get("x_groq") or {}).get("usage") or usage
                    choices = data.get("choices") or [{}]
                    delta = (choices[0].get("delta") or {}).get("content")
                    if delta:
                        text += delta
                        yield text
        except httpx.HTTPError as error:
            raise ProviderError(f"{self.name}: {type(error).__name__}") from error
        except (ValueError, AttributeError, TypeError) as error:
            raise ProviderError(f"{self.name}: unexpected response") from error
        yield self._completion(text, usage)

    @property
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"}

    def _body(self, messages: list[Message], max_tokens: int) -> dict:
        return {"model": self._model, "messages": messages, "temperature": 0, "max_tokens": max_tokens, **self._extra}

    def _check(self, response: httpx.Response) -> None:
        if response.status_code == 429:
            self._cooldown_until = time.monotonic() + _retry_after(response)
            raise ProviderError(f"{self.name}: rate limited")
        if response.status_code >= 400:
            raise ProviderError(f"{self.name}: HTTP {response.status_code} {response.text[:200]}")

    def _completion(self, text: str | None, usage: dict | None) -> Completion:
        if not text or not text.strip():
            raise ProviderError(f"{self.name}: empty answer")
        return Completion(text.strip(), (usage or {}).get("total_tokens") or 0, self.name)


def _retry_after(response: httpx.Response) -> float:
    try:
        return min(max(float(response.headers["retry-after"]), 1.0), MAX_COOLDOWN_S)
    except (KeyError, ValueError):
        return DEFAULT_COOLDOWN_S
