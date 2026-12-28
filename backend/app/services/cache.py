"""Reuses earlier answers, so repeated questions don't spend the free language model quota."""

import hashlib
import re
from dataclasses import dataclass
from uuid import UUID

import asyncpg

from app.db.pool import to_vector
from app.schemas.api import Wire, AnswerSegment, Candidate, Citation

from .generation.numbers import numbers

LIBRARY_DAYS = 30


class CachedAnswer(Wire):
    kind: str
    segments: list[AnswerSegment]
    citations: list[Citation]
    candidates: list[Candidate]
    passages_searched: int


@dataclass
class Corpus:
    """The documents one visitor's question is searched against."""

    key: str
    document_ids: set[UUID]
    private: bool


@dataclass
class Entry:
    id: UUID
    question: str
    asked_by: UUID
    top_passage: UUID
    cited: set[UUID]
    answer: CachedAnswer
    similarity: float


# Raise this when answers are written differently, so none from before are reused.
ANSWERS_VERSION = 4


class AnswerCache:
    def __init__(self, pool: asyncpg.Pool, made_with: str, threshold: float):
        self._pool = pool
        self._made_with = f"{ANSWERS_VERSION}|{made_with}"
        self.threshold = threshold

    async def corpus(self, visitor: UUID) -> Corpus:
        rows = await self._pool.fetch(
            """select id, session_id is not null as private from folio.documents
               where status = 'ready' and (session_id is null or session_id = $1) and (expires_at is null or expires_at > now())
               order by id""", visitor)
        fingerprint = "|".join([self._made_with, *(str(r["id"]) for r in rows)])
        return Corpus(hashlib.sha256(fingerprint.encode()).hexdigest(), {r["id"] for r in rows}, any(r["private"] for r in rows))

    async def exact(self, corpus: Corpus, question: str) -> Entry | None:
        row = await self._pool.fetchrow(
            "select *, 1.0::float8 as similarity from folio.answer_cache where corpus = $1 and question_key = $2 and expires_at > now()",
            corpus.key, question_key(question))
        return _entry(row)

    async def nearest(self, corpus: Corpus, vector: list[float]) -> Entry | None:
        """The closest answered question. "Not found" is only reused for the very same question."""
        row = await self._pool.fetchrow(
            """select *, (1 - (embedding operator(extensions.<=>) $2::text::extensions.vector))::float8 as similarity
               from folio.answer_cache where corpus = $1 and kind = 'answer' and expires_at > now()
               order by embedding operator(extensions.<=>) $2::text::extensions.vector limit 1""",
            corpus.key, to_vector(vector))
        return _entry(row)

    async def count_hit(self, entry: Entry) -> None:
        await self._pool.execute("update folio.answer_cache set hits = hits + 1 where id = $1", entry.id)

    async def save(self, corpus: Corpus, visitor: UUID, question: str, vector: list[float], top_passage: UUID, answer: CachedAnswer) -> None:
        # An upload can finish between fingerprinting the documents and searching them. Saving that answer
        # under the library's fingerprint would show one visitor's file to everybody.
        if not {c.passage.document_id for c in answer.candidates} <= corpus.document_ids:
            return
        await self._pool.execute(
            """insert into folio.answer_cache
                 (corpus, session_id, asked_by, question, question_key, embedding, top_passage, cited, kind, answer, expires_at)
               values ($1, $2, $3, $4, $5, $6::text::extensions.vector, $7, $8, $9, $10::text::jsonb,
                 -- An answer from uploads goes when the first of them does.
                 coalesce((select min(expires_at) from folio.documents where session_id = $2 and expires_at > now()),
                          now() + make_interval(days => $11)))
               on conflict (corpus, question_key) do update set
                 asked_by = excluded.asked_by, question = excluded.question, embedding = excluded.embedding,
                 top_passage = excluded.top_passage, cited = excluded.cited, kind = excluded.kind, answer = excluded.answer,
                 created_at = now(), expires_at = excluded.expires_at""",
            corpus.key, visitor if corpus.private else None, visitor, question, question_key(question), to_vector(vector),
            top_passage, list({c.passage_id for c in answer.citations}), answer.kind, answer.model_dump_json(), LIBRARY_DAYS)

    async def forget(self, visitor: UUID) -> None:
        """Called when an upload is removed: answers can quote it."""
        await self._pool.execute("delete from folio.answer_cache where session_id = $1", visitor)

    async def sweep(self) -> None:
        await self._pool.execute("delete from folio.answer_cache where expires_at <= now()")


# Small words that turn a question into a different one while hardly moving its embedding.
_DECISIVE = frozenset(
    "not no never without except before after during while until since over under above below more less most least minimum maximum "
    "min max first last all any only".split())


def same_question(question: str, entry: Entry, ranked: list[UUID], context_size: int) -> bool:
    """Similar wording is not enough. Both questions must state the same numbers and conditions, and lead to the same evidence."""
    return (
        numbers(question) == numbers(entry.question)
        and _decisive(question) == _decisive(entry.question)
        and bool(ranked) and ranked[0] == entry.top_passage
        and entry.cited <= set(ranked[:context_size])
    )


def question_key(question: str) -> str:
    return re.sub(r"\W+", " ", question).strip().lower()


def _decisive(question: str) -> set[str]:
    words = set(re.findall(r"\w+", re.sub(r"n['’]t\b", " not", question.lower())))
    return {"during" if w == "while" else w for w in _DECISIVE & words}


def _entry(row: asyncpg.Record | None) -> Entry | None:
    if row is None:
        return None
    return Entry(id=row["id"], question=row["question"], asked_by=row["asked_by"], top_passage=row["top_passage"],
                 cited=set(row["cited"]), answer=CachedAnswer.model_validate_json(row["answer"]), similarity=row["similarity"])
