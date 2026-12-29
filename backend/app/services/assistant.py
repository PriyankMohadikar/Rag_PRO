import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from app.core.config import Settings
from app.core.errors import MemoraError
from app.providers.llm.router import ModelRouter
from app.schemas.api import (
    Answer, AnswerEvent, AnswerSegment, CacheDecision, Candidate, Citation, DoneEvent, ErrorEvent, Passage, SegmentEvent,
    StageEvent, StageTime, Trace,
)

from .cache import AnswerCache, CachedAnswer, Entry, same_question
from .generation.answer import Written, quote_source, write_answer
from .generation.rewrite import Rewrite, rewrite
from .retrieval.search import Hit, Retriever, clear_winner

logger = logging.getLogger(__name__)

NOT_FOUND = "Your documents don’t answer this. Nothing in them covers the question."
CLOSEST = "Your documents don’t say this outright. The closest passage says:"


class Assistant:
    """Answers one question: rewrite, check earlier answers, search, rerank, write. Yields events along the way."""

    def __init__(self, retriever: Retriever, cache: AnswerCache, answer_router: ModelRouter, rewrite_router: ModelRouter,
                 settings: Settings):
        self._retriever = retriever
        self._cache = cache
        self._answer_router = answer_router
        self._rewrite_router = rewrite_router
        self._settings = settings

    async def ask(self, question: str, history: list[str], visitor: UUID, skip_cache: bool) -> AsyncIterator[AnswerEvent]:
        try:
            async for event in self._ask(question, history, visitor, skip_cache):
                yield event
        except MemoraError as error:
            yield ErrorEvent(detail=str(error))
        except Exception:
            logger.exception("Could not answer")
            yield ErrorEvent(detail="Something went wrong while answering. Ask again.")

    async def _ask(self, question: str, history: list[str], visitor: UUID, skip_cache: bool) -> AsyncIterator[AnswerEvent]:
        run = _Run(question)
        turns = self._settings.history_turns
        yield StageEvent(stage="rewrite")
        with run.timed("rewrite"):
            run.asked = asked = await rewrite(question, history[-turns:] if turns else [], self._rewrite_router)
        threshold = self._cache.threshold
        if asked.unclear:
            text = f"What does “{asked.unclear}” refer to? Name the thing you mean and ask again."
            for event in _emit(run.answer(_content("clarify", _plain(text), [], 0), CacheDecision(outcome="skipped", threshold=threshold))):
                yield event
            return

        yield StageEvent(stage="cache")
        with run.timed("cache"):
            corpus = await self._cache.corpus(visitor)
            same = None if skip_cache else await self._cache.exact(corpus, asked.question)
        if same:
            await self._cache.count_hit(same)
            decision = CacheDecision(outcome="exact", nearest_question=_own(same, visitor), similarity=1, threshold=threshold)
            for event in _emit(run.answer(same.answer, decision)):
                yield event
            return

        yield StageEvent(stage="search")
        with run.timed("search"):
            vector = await self._retriever.embed(asked.question)
            (hits, searched), near = await asyncio.gather(
                self._retriever.search(asked.question, vector, visitor), self._cache.nearest(corpus, vector))
        yield StageEvent(stage="rerank")
        with run.timed("rerank"):
            hits = await self._retriever.rerank(asked.question, hits)
            context = await self._retriever.context(hits)

        decision = CacheDecision(outcome="skipped" if skip_cache else "miss", threshold=threshold)
        if near and not skip_cache:
            decision.similarity, decision.nearest_question = round(near.similarity, 4), _own(near, visitor)
            if near.similarity >= threshold:
                if same_question(asked.question, near, hits[0].id if hits else None, {h.id for h in context}):
                    decision.outcome = "similar"
                    await self._cache.count_hit(near)
                    for event in _emit(run.answer(near.answer, decision)):
                        yield event
                    return
                decision.outcome = "rejected"

        if not hits:
            for event in _emit(run.answer(_content("not-found", _plain(NOT_FOUND), hits, searched), decision)):
                yield event
            return

        yield StageEvent(stage="answer")
        written = Written()
        shown: list[SegmentEvent] = []
        with run.timed("answer"):
            async for written in write_answer(asked.question, context, self._answer_router):
                now = _segments(written.segments, written.citations)
                for i, event in enumerate(now):
                    if i >= len(shown) or event != shown[i]:
                        yield event
                shown = now
            # Models skip a rule that is worded more widely than the question, such as one about trips when asked about
            # a hotel. No wording of the prompt changed that, so the source speaks for itself.
            best = clear_winner(hits)
            if best and all(c.passage_id != best.id for c in written.citations):
                if not written.segments:
                    written.segments.append(AnswerSegment(text=CLOSEST, citation=None))
                quote_source(written, best, await self._retriever.best_words(asked.question, best))
                for event in _segments(written.segments, written.citations)[len(shown):]:
                    yield event
        run.llm_calls += 1
        run.tokens += written.tokens
        content = _content("answer" if written.segments else "not-found", written if written.segments else _plain(NOT_FOUND), hits, searched)
        # Saved before the stream ends, so asking again straight away already finds it.
        await self._save(corpus, visitor, asked.question, vector, hits[0].id, content)
        for event in _emit(run.answer(content, decision), already_shown=bool(written.segments)):
            yield event

    async def _save(self, *args) -> None:
        try:
            await self._cache.save(*args)
        except Exception:
            logger.exception("Could not save the answer for reuse")  # The visitor still gets it.


class _Run:
    """Collects what the X-ray shows about one question."""

    def __init__(self, question: str):
        self.question = question
        self.asked = Rewrite(question)
        self.stages: list[StageTime] = []
        self.llm_calls = 0
        self.tokens = 0

    @contextmanager
    def timed(self, stage):
        start = time.perf_counter()
        yield
        self.stages.append(StageTime(id=stage, ms=round((time.perf_counter() - start) * 1000, 2)))

    def answer(self, content: CachedAnswer, cache: CacheDecision) -> Answer:
        return Answer(
            id=uuid4(), kind=content.kind, segments=content.segments, citations=content.citations,
            trace=Trace(
                question=self.question, standalone_question=self.asked.question, rewritten=self.asked.rewritten, cache=cache,
                candidates=content.candidates, passages_searched=content.passages_searched, stages=self.stages,
                llm_calls=self.asked.llm_calls + self.llm_calls, tokens=self.asked.tokens + self.tokens))


def _own(entry: Entry, visitor: UUID) -> str | None:
    """The library's answers are shared between visitors, but what someone else typed is not."""
    return entry.question if entry.asked_by == visitor else None


def _plain(text: str) -> Written:
    return Written(segments=[AnswerSegment(text=text, citation=None)])


def _content(kind: str, written: Written, hits: list[Hit], searched: int) -> CachedAnswer:
    cited = {c.passage_id: c.n for c in reversed(written.citations)}
    return CachedAnswer(kind=kind, segments=written.segments, citations=written.citations,
                        candidates=[_candidate(h, cited.get(h.id)) for h in hits], passages_searched=searched)


def _segments(segments: list[AnswerSegment], citations: list[Citation]) -> list[SegmentEvent]:
    by_number = {c.n: c for c in citations}
    return [SegmentEvent(index=i, text=s.text, citation=by_number.get(s.citation)) for i, s in enumerate(segments)]


def _emit(answer: Answer, already_shown: bool = False) -> list[AnswerEvent]:
    return [*([] if already_shown else _segments(answer.segments, answer.citations)), DoneEvent(answer=answer)]


def _candidate(hit: Hit, citation: int | None) -> Candidate:
    return Candidate(
        passage=Passage(id=hit.id, document_id=hit.document_id, page=hit.page, heading_path=hit.heading_path, text=hit.content),
        keyword_rank=hit.keyword_rank, similarity_rank=hit.similarity_rank, fused_rank=hit.fused_rank,
        rerank_rank=hit.rerank_rank, rerank_score=round(hit.rerank_score, 4), citation=citation)
