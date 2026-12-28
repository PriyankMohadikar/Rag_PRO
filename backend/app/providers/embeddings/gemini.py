import asyncio
import logging
import re
import time
from typing import Protocol

import httpx

from app.core.errors import ServiceUnavailable

logger = logging.getLogger(__name__)

BATCH_SIZE = 50
ATTEMPTS = 3
# The free tier counts texts per minute. A visitor won't wait long for an answer, but a long document can.
QUESTION_PATIENCE_S = 15.0
PASSAGES_PATIENCE_S = 900.0


class Embedder(Protocol):
    model: str

    async def embed_question(self, question: str) -> list[float]: ...

    async def embed_passages(self, passages: list[tuple[str, str]]) -> list[list[float]]:
        """Takes (heading, text) pairs."""
        ...


class GeminiEmbedder:
    """gemini-embedding-2 takes the task as a text prefix, and normalises shortened vectors itself."""

    def __init__(self, api_key: str, model: str, dimensions: int, client: httpx.AsyncClient):
        self.model = model
        self._api_key = api_key
        self._dimensions = dimensions
        self._client = client

    async def embed_question(self, question: str) -> list[float]:
        return (await self._embed([f"task: question answering | query: {question}"], QUESTION_PATIENCE_S))[0]

    async def embed_passages(self, passages: list[tuple[str, str]]) -> list[list[float]]:
        texts = [f"title: {heading or 'none'} | text: {text}" for heading, text in passages]
        vectors: list[list[float]] = []
        for i in range(0, len(texts), BATCH_SIZE):
            vectors += await self._embed(texts[i : i + BATCH_SIZE], PASSAGES_PATIENCE_S)
        return vectors

    async def _embed(self, texts: list[str], patience_s: float) -> list[list[float]]:
        if not self._api_key:
            raise ServiceUnavailable("Search isn't set up yet: the Gemini API key is missing.")
        # One request per text inside the batch. Several texts in a single request would be merged into one vector.
        requests = [{"model": f"models/{self.model}", "content": {"parts": [{"text": t}]},
                     "outputDimensionality": self._dimensions} for t in texts]
        give_up_at = time.monotonic() + patience_s
        failures = 0
        while True:
            try:
                response = await self._client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:batchEmbedContents",
                    headers={"x-goog-api-key": self._api_key}, json={"requests": requests}, timeout=60)
            except httpx.HTTPError as error:
                problem = type(error).__name__
                wait = 2.0 ** (failures + 1)
                failures += 1
            else:
                if response.status_code == 200:
                    vectors = [e["values"] for e in response.json()["embeddings"]]
                    if len(vectors) != len(texts) or any(len(v) != self._dimensions for v in vectors):
                        raise RuntimeError("The embedding model returned vectors of an unexpected shape.")
                    return vectors
                problem = f"HTTP {response.status_code}: {response.text[:300]}"
                if response.status_code == 429:
                    if "PerDay" in response.text:
                        logger.warning("Embedding quota for today is used up: %s", problem)
                        raise ServiceUnavailable("Today’s free search quota is used up. Try again tomorrow.")
                    wait = _retry_delay(response)
                elif response.status_code in (500, 502, 503, 504):
                    wait = 2.0 ** (failures + 1)
                    failures += 1
                else:
                    break
            if failures >= ATTEMPTS or time.monotonic() + wait > give_up_at:
                break
            logger.info("Embedding will be tried again in %.0f s: %s", wait, problem)
            await asyncio.sleep(wait)
        logger.warning("Embedding failed: %s", problem)
        raise ServiceUnavailable("The search model is busy or out of quota right now. Try again in a few minutes.") from RuntimeError(problem)


def _retry_delay(response: httpx.Response) -> float:
    """Google says how long to wait inside the error body."""
    found = re.search(r'"retryDelay":\s*"([\d.]+)s"', response.text)
    return min(60.0, float(found[1]) + 1) if found else 15.0
