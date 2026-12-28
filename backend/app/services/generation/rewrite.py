"""Turns a follow-up into a question that stands on its own, so the search sees the whole topic."""

import logging
import re
from dataclasses import dataclass

from app.core.errors import ServiceUnavailable
from app.providers.llm.base import Message
from app.providers.llm.router import ModelRouter

logger = logging.getLogger(__name__)

_POINTS_BACK = re.compile(r"\b(it|its|they|them|their|that|those|this|these|the same|the other)\b", re.I)
_CONTINUES = re.compile(r"^(and|or|but|so|what about|how about|what if|why|also)\b", re.I)
# Up to this many words a question may be leaning on the one before without a word that shows it.
_SHORT = 5
_UNCLEAR = "UNCLEAR"

_SYSTEM = f"""Rewrite the follow-up question so it can be understood without the earlier question.
Replace words such as "it", "that" or "they" with what they refer to, and fill in a topic that was left out.
Do not answer it. Do not add facts. If it already makes sense alone, repeat it unchanged.
If you cannot tell what it refers to, reply {_UNCLEAR}.
Reply with the question only."""


def _turn(earlier: str, question: str) -> str:
    return f"Earlier question: {earlier}\nFollow-up: {question}"


# Sent as real chat turns: small models copy examples written inside the instructions.
_EXAMPLES = [
    (_turn("How long is the warranty on the pump?", "Can it be extended?"), "Can the warranty on the pump be extended?"),
    (_turn("What is the parking fee on weekdays?", "And at weekends?"), "What is the parking fee at weekends?"),
    (_turn("Who approves a new laptop?", "What are the library opening hours?"), "What are the library opening hours?"),
    (_turn("When is the canteen open?", "Where is the first-aid kit kept and who refills it?"),
     "Where is the first-aid kit kept and who refills it?"),
]


@dataclass
class Rewrite:
    question: str
    rewritten: bool = False
    # Set when the question can't be understood: the word that points at nothing.
    unclear: str | None = None
    llm_calls: int = 0
    tokens: int = 0


async def rewrite(question: str, history: list[str], router: ModelRouter) -> Rewrite:
    pointer = _POINTS_BACK.search(question)
    words = len(question.split())
    if not history:
        # "Can it be extended?" with nothing before it. Longer questions usually explain themselves.
        return Rewrite(question, unclear=pointer[1].lower() if pointer and words <= _SHORT else None)
    leans_back = bool(pointer or _CONTINUES.match(question))
    if not leans_back and words > _SHORT:
        return Rewrite(question)

    earlier = " / ".join(history)
    # Searching with both questions finds roughly the right passages, which beats not answering.
    both = f"{question.rstrip('?')} ({earlier.rstrip('?')})?"
    messages: list[Message] = [{"role": "system", "content": _SYSTEM}]
    for asked, wanted in _EXAMPLES:
        messages += [{"role": "user", "content": asked}, {"role": "assistant", "content": wanted}]
    messages.append({"role": "user", "content": _turn(earlier, question)})
    try:
        result, completion = await router.complete(messages, lambda text: _parse(text, earlier, question), max_tokens=600)
    except ServiceUnavailable:
        logger.warning("No model could rewrite the follow-up")
        if not leans_back:
            return Rewrite(question)  # Only short, so it was probably complete already.
        return Rewrite(both, rewritten=True)
    if result is None:
        # Only ask back about a word that is really there. "What does E4 mean and how do I fix it?" explains
        # its own "it", and "Introduction of Zerodha" after another topic is simply a new question.
        unclear = pointer[1].lower() if pointer and words <= _SHORT else None
        continues = leans_back and not pointer
        return Rewrite(both if continues else question, rewritten=continues, unclear=unclear, llm_calls=1, tokens=completion.tokens)
    if words <= _SHORT and pointer and re.search(rf"\b{re.escape(pointer[1])}\b", result, re.I):
        return Rewrite(both, rewritten=True, llm_calls=1, tokens=completion.tokens)  # "And its revenue?" is still vague.
    return Rewrite(result, rewritten=_key(result) != _key(question), llm_calls=1, tokens=completion.tokens)


def _parse(text: str, earlier: str, question: str) -> str | None:
    line = text.strip().splitlines()[0].strip(" \"'“”*")
    if line.upper().startswith(_UNCLEAR):
        return None
    if not line or len(line) > 2 * (len(earlier) + len(question)) + 40:
        raise ValueError("the rewritten question is empty or rambling")
    return line


def _key(question: str) -> str:
    return re.sub(r"\W+", " ", question).strip().lower()
