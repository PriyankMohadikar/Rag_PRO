"""Asks thirty questions with known answers and counts how many come out right.

    uv run python -m evals.run                    the settings as they are
    uv run python -m evals.run --neighbours 0 2   compares two settings

Uses the real embedding model, reranker and Groq model, but a database of its own on this computer, so nothing
in Supabase is touched. Vectors and replies are kept in evals/.cache: a prompt that hasn't changed is not paid for twice,
and two settings differ only where the prompts do.
"""

import argparse
import asyncio
import hashlib
import json
import re
import tempfile
import time
import uuid
from contextvars import ContextVar
from pathlib import Path

import asyncpg
import httpx
import pgserver

from app.core.config import BACKEND_DIR, REPO_DIR, Settings
from app.core.container import assemble
from app.db.migrate import migrate
from app.db.pool import create_pool
from app.providers.embeddings.gemini import GeminiEmbedder
from app.providers.llm.base import Completion, ProviderError
from app.providers.llm.openai_compatible import OpenAICompatibleModel
from app.providers.llm.router import ModelRouter
from app.providers.rerank.flashrank_reranker import FlashRankReranker
from app.providers.storage import LocalStorage

from .questions import CASES, Case

HERE = Path(__file__).parent
DOCUMENTS = [*sorted((REPO_DIR / "sample-docs").glob("*.pdf")), HERE / "site-safety-manual.pdf"]


# What the language model was given for the question being asked.
CONTEXT: ContextVar[list[str]] = ContextVar("context")
AT_ONCE = 5
# The limit a minute is back within seconds. A longer wait means the one for the day, 100 answers, is used up.
LONG_WAIT_S = 120


class Saved:
    """A small store on disk, keyed by what was asked."""

    def __init__(self, name: str):
        self._path = HERE / ".cache" / f"{name}.json"
        self._path.parent.mkdir(exist_ok=True)
        self._items = json.loads(self._path.read_text("utf-8")) if self._path.exists() else {}

    @staticmethod
    def _key(asked) -> str:
        return hashlib.sha256(json.dumps(asked).encode()).hexdigest()

    def get(self, asked):
        return self._items.get(self._key(asked))

    def put(self, asked, value) -> None:
        self._items[self._key(asked)] = value
        self._path.write_text(json.dumps(self._items), "utf-8")


class SavedEmbedder:
    def __init__(self, inner: GeminiEmbedder):
        self.model = inner.model
        self._inner = inner
        self._saved = Saved("vectors")

    async def embed_question(self, question: str) -> list[float]:
        if not (vector := self._saved.get(question)):
            vector = await self._inner.embed_question(question)
            self._saved.put(question, vector)
        return vector

    async def embed_passages(self, passages: list[tuple[str, str]]) -> list[list[float]]:
        if not (vectors := self._saved.get(passages)):
            vectors = await self._inner.embed_passages(passages)
            self._saved.put(passages, vectors)
        return vectors


class PatientModel:
    """Waits when the free limit is reached. Falling back to another model would change what is measured."""

    available = True

    def __init__(self, inner: OpenAICompatibleModel, take: int):
        self.name = inner.name
        self._inner = inner
        self._take = take
        self._saved = Saved("replies")
        self._asking: dict[str, asyncio.Lock] = {}

    async def stream(self, messages, *, max_tokens):
        CONTEXT.get().append(messages[-1]["content"])
        # Two settings that lead to the same prompt share one reply.
        async with self._asking.setdefault(messages[-1]["content"], asyncio.Lock()):
            reply = await self._reply(messages, max_tokens)
        yield Completion(reply[0], reply[1], self.name)

    async def _reply(self, messages, max_tokens: int) -> list:
        asked = [messages, self._take]
        if not (reply := self._saved.get(asked)):
            for _ in range(30):
                while not self._inner.available:
                    if self._inner._cooldown_until - time.monotonic() > LONG_WAIT_S:
                        raise SystemExit("Groq's free limit for today is used up. Saved replies are kept, so run this again tomorrow")
                    await asyncio.sleep(1)
                try:
                    done = await self._inner.complete(messages, max_tokens=max_tokens)
                    break
                except ProviderError as error:
                    if "rate limited" not in str(error):
                        raise
            else:
                raise ProviderError("the free limit did not come back")
            reply = [done.text, done.tokens]
            self._saved.put(asked, reply)
        return reply


def _plain(text: str) -> str:
    return " ".join(re.sub(r"\[[A-Z]\d+\] ", " ", text).split())


async def ask(services, case: Case) -> dict:
    given: list[str] = []
    CONTEXT.set(given)
    answer = None
    async for event in services.assistant.ask(case.question, [], uuid.uuid4(), True):
        if event.type == "error":
            raise SystemExit(event.detail)
        if event.type == "done":
            answer = event.answer
    text = " ".join(s.text for s in answer.segments)
    context = _plain("".join(given))
    if case.kind == "absent":
        # Showing the closest passage while saying it isn't an answer is honest too.
        right = answer.kind == "not-found" or text.startswith("Your documents don’t say this outright")
    else:
        right = answer.kind == "answer" and all(re.search(p, text, re.I) for p in case.says)
    return {"kind": case.kind, "question": case.question, "right": right, "text": text, "tokens": answer.trace.tokens,
            "found": all(_plain(n) in context for n in case.needs),
            "quotes": [c.quote for c in answer.citations]}


async def measure(neighbours: int, pool, files: Path, embedder, reranker, model, cases: list[Case]) -> list[dict]:
    settings = Settings(neighbour_size=neighbours)
    services = assemble(settings, pool, LocalStorage(files), embedder, reranker, ModelRouter([model]), ModelRouter([]))
    turns = asyncio.Semaphore(AT_ONCE)

    async def one(case: Case) -> dict:
        async with turns:
            return await ask(services, case)

    return await asyncio.gather(*(asyncio.create_task(one(case)) for case in cases))


def report(neighbours: int, results: list[dict]) -> None:
    print(f"\n===== {neighbours} neighbours =====")
    for r in results:
        if not r["right"] or not r["found"]:
            print(f"{'ok   ' if r['right'] else 'WRONG'} {'' if r['found'] else '(text missing) '}{r['question']}\n        {r['text']}")
    print(f"\n{'':8}right answers   text reached the model")
    for kind in dict.fromkeys(r["kind"] for r in results):
        group = [r for r in results if r["kind"] == kind]
        found = "" if kind == "absent" else f"{sum(r['found'] for r in group)}/{len(group)}"
        print(f"{kind:8}{sum(r['right'] for r in group)}/{len(group):<14}{found}")
    print(f"{'all':8}{sum(r['right'] for r in results)}/{len(results)}, {sum(r['tokens'] for r in results) / len(results):.0f} tokens a question")


async def main() -> None:
    settings = Settings()
    options = argparse.ArgumentParser()
    options.add_argument("--neighbours", type=int, nargs="+", default=[settings.neighbour_size],
                         help="how many of the best passages bring their neighbours")
    options.add_argument("--take", type=int, default=1, help="another number asks the model afresh")
    options.add_argument("--only", choices=sorted({c.kind for c in CASES}), help="ask just one kind of question")
    chosen = options.parse_args()
    cases = [c for c in CASES if chosen.only in (None, c.kind)]

    server = pgserver.get_server(BACKEND_DIR / ".pgdata")
    admin = await asyncpg.connect(server.get_uri())
    name = f"eval_{uuid.uuid4().hex[:8]}"
    await admin.execute(f"create database {name}")
    try:
        connection = await asyncpg.connect(server.get_uri(name))
        await migrate(connection)
        await connection.close()
        async with httpx.AsyncClient() as http:
            embedder = SavedEmbedder(GeminiEmbedder(settings.gemini_api_key, settings.embedding_model, settings.embedding_dimensions, http))
            reranker = FlashRankReranker(settings.rerank_model, settings.model_cache_dir)
            model = PatientModel(OpenAICompatibleModel(
                "Groq", "https://api.groq.com/openai/v1", settings.groq_api_key, settings.groq_answer_model, http,
                settings.llm_timeout_s, {"reasoning_effort": "low"}), chosen.take)
            pool = await create_pool(server.get_uri(name))
            with tempfile.TemporaryDirectory() as folder:
                files = Path(folder)
                library = assemble(settings, pool, LocalStorage(files), embedder, reranker, ModelRouter([]), ModelRouter([])).ingestion
                for path in DOCUMENTS:
                    assert await library.add_to_library(path.stem, path)
                every = await asyncio.gather(*(measure(n, pool, files, embedder, reranker, model, cases) for n in chosen.neighbours))
                await library.close()
            await pool.close()
    finally:
        await admin.execute(f"drop database {name} with (force)")
        await admin.close()
        server.cleanup()

    for n, results in zip(chosen.neighbours, every, strict=True):
        report(n, results)
    (HERE / ".cache" / f"results-{chosen.take}.json").write_text(
        json.dumps(dict(zip(chosen.neighbours, every)), indent=1, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    asyncio.run(main())
