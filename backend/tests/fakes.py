"""Stand-ins for the services that need a network and a key. The database and the reranker are real."""

import asyncio
import hashlib
import json
import re

from app.providers.llm.base import Completion, Message, ProviderError


class WordEmbedder:
    """Texts that share words get similar vectors. Enough to exercise the search, not to judge its quality."""

    model = "fake"

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * 768
        for word in re.findall(r"[a-z0-9]{3,}", text.lower()):
            vector[int(hashlib.md5(word[:5].encode()).hexdigest(), 16) % 768] += 1.0
        norm = sum(v * v for v in vector) ** 0.5 or 1.0
        return [v / norm for v in vector] if any(vector) else [1.0] + [0.0] * 767

    async def embed_question(self, question: str) -> list[float]:
        return self._vector(question)

    async def embed_passages(self, passages: list[tuple[str, str]]) -> list[list[float]]:
        return [self._vector(f"{heading} {text}") for heading, text in passages]


class ScriptedModel:
    """Gives the replies it was told to, then repeats the last one."""

    def __init__(self, *replies: str | Exception, name: str = "scripted"):
        self.name = name
        self.available = True
        self.replies = list(replies)
        self.seen: list[list[Message]] = []

    async def stream(self, messages: list[Message], *, max_tokens: int):
        completion = await self.complete(messages, max_tokens=max_tokens)
        for end in range(1, len(completion.text) + 1):
            yield completion.text[:end]
        yield completion

    async def complete(self, messages: list[Message], *, max_tokens: int) -> Completion:
        self.seen.append(messages)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return Completion(reply, 100, self.name)


class QuotingModel:
    """Answers with the first sentence of the best passage, so a real run needs no key."""

    name = "quoting"
    available = True

    async def complete(self, messages: list[Message], *, max_tokens: int) -> Completion:
        raise ProviderError("this stand-in can't rewrite")

    async def stream(self, messages: list[Message], *, max_tokens: int):
        first = re.search(r"\[A1\] (.+)", messages[-1]["content"])
        text = json.dumps({"answer": [{"cite": ["A1"], "text": first[1]}]})
        for end in range(8, len(text), 8):
            await asyncio.sleep(0.03)
            yield text[:end]
        yield Completion(text, 100, self.name)
