import logging
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from typing import TypeVar

import httpx

from app.core.config import Settings
from app.core.errors import ServiceUnavailable

from .base import Completion, LanguageModel, Message, ProviderError
from .openai_compatible import OpenAICompatibleModel

logger = logging.getLogger(__name__)
T = TypeVar("T")

_ALL_BUSY = "Every free language model is busy or out of quota right now. Try again in a few minutes."


class ModelRouter:
    """Tries models in order until one gives a usable answer."""

    def __init__(self, models: list[LanguageModel]):
        self._models = models

    async def complete(self, messages: list[Message], parse: Callable[[str], T], *, max_tokens: int) -> tuple[T, Completion]:
        """`parse` raises ValueError for unusable output, which counts as a failure of that model."""
        for model in self._available():
            with _next_on_failure(model):
                completion = await model.complete(messages, max_tokens=max_tokens)
                return parse(completion.text), completion
        raise ServiceUnavailable(_ALL_BUSY)

    async def stream(self, messages: list[Message], parse: Callable[[str], T], *,
                     max_tokens: int) -> AsyncIterator[str | tuple[T, Completion]]:
        """Yields the text so far as it grows, then the parsed result. If a model fails halfway, the text starts over."""
        for model in self._available():
            with _next_on_failure(model):
                async for part in model.stream(messages, max_tokens=max_tokens):
                    if isinstance(part, Completion):
                        yield parse(part.text), part
                        return
                    yield part
        raise ServiceUnavailable(_ALL_BUSY)

    def _available(self) -> Iterator[LanguageModel]:
        return (m for m in self._models if m.available)


@contextmanager
def _next_on_failure(model: LanguageModel) -> Iterator[None]:
    try:
        yield
    except ProviderError as error:
        logger.warning("Model failed, trying the next: %s", error)
    except ValueError as error:
        logger.warning("%s gave unusable output, trying the next: %s", model.name, error)


_ANSWER_FORMAT = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": {
    "type": "object", "required": ["answer"], "properties": {"answer": {"type": "array", "maxItems": 3, "items": {
        "type": "object", "required": ["cite", "text"], "properties": {
            "cite": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3}, "text": {"type": "string"}}}}}}}}


def build_routers(settings: Settings, client: httpx.AsyncClient) -> tuple[ModelRouter, ModelRouter]:
    """Returns (answering, rewriting)."""
    if settings.local_llm_model:
        def local(extra: dict | None = None) -> ModelRouter:
            # Ollama ignores the key, but an empty one marks a model as not configured.
            return ModelRouter([OpenAICompatibleModel("Local", settings.local_llm_url, "ollama", settings.local_llm_model,
                                                      client, settings.local_llm_timeout_s, extra)])
        # Small models drift from a format they are only told about, so Ollama enforces it.
        return local({"response_format": _ANSWER_FORMAT}), local()

    def groq(model: str) -> OpenAICompatibleModel:
        # gpt-oss models reason before answering. Low effort keeps that short, which saves tokens per minute.
        return OpenAICompatibleModel("Groq", "https://api.groq.com/openai/v1", settings.groq_api_key, model, client,
                                     settings.llm_timeout_s, {"reasoning_effort": "low"})

    openrouter = OpenAICompatibleModel("OpenRouter", "https://openrouter.ai/api/v1", settings.openrouter_api_key,
                                       settings.openrouter_model, client, settings.llm_timeout_s)
    gemini = OpenAICompatibleModel("Gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
                                   settings.gemini_api_key, settings.gemini_model, client, settings.llm_timeout_s)
    return (
        ModelRouter([groq(settings.groq_answer_model), openrouter, gemini]),
        ModelRouter([groq(settings.groq_rewrite_model), gemini, openrouter]),
    )
