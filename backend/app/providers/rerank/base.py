from typing import Protocol


class Reranker(Protocol):
    async def score(self, question: str, passages: list[str]) -> list[float]:
        """How well each passage answers the question, from 0 to 1, in the order given."""
        ...
