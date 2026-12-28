from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


class ProviderError(Exception):
    """This provider couldn't answer. The router moves on to the next one."""


@dataclass
class Completion:
    text: str
    tokens: int
    provider: str


Message = dict[str, str]


class LanguageModel(Protocol):
    name: str

    @property
    def available(self) -> bool: ...

    async def complete(self, messages: list[Message], *, max_tokens: int) -> Completion: ...

    def stream(self, messages: list[Message], *, max_tokens: int) -> AsyncIterator[str | Completion]:
        """Yields everything written so far, again and again as it grows, then the Completion."""
        ...
