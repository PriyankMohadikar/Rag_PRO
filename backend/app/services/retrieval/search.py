from dataclasses import dataclass
from uuid import UUID

import asyncpg

from app.core.config import Settings
from app.db.pool import to_vector
from app.providers.embeddings.gemini import Embedder
from app.providers.rerank.base import Reranker
from app.services.ingestion.chunk import columns, join, sentences

# One passage is the clear winner when it scores at least this much and the next one at most that much.
CLEAR_SCORE = 0.5
CLEAR_NEXT = 0.1


@dataclass
class Hit:
    id: UUID
    document_id: UUID
    document_name: str
    page: int
    heading_path: list[str]
    content: str
    keyword_rank: int | None
    similarity_rank: int | None
    # 0 for a passage that no search found and that only stands beside one of the best.
    fused_rank: int = 0
    rerank_rank: int = 0
    rerank_score: float = 0.0


class Retriever:
    """Keyword and vector search fused in the database, then reordered by a cross-encoder."""

    def __init__(self, pool: asyncpg.Pool, embedder: Embedder, reranker: Reranker, settings: Settings):
        self._pool = pool
        self._embedder = embedder
        self._reranker = reranker
        self._settings = settings

    async def embed(self, question: str) -> list[float]:
        return await self._embedder.embed_question(question)

    async def search(self, question: str, vector: list[float], visitor: UUID) -> tuple[list[Hit], int]:
        """Returns the fused hits and how many passages were searched."""
        rows = await self._pool.fetch(
            """select h.*, d.name as document_name, folio.visible_passages($3) as searched
               from folio.hybrid_search($1, $2::text::extensions.vector, $3, $4) h
               join folio.documents d on d.id = h.document_id
               order by h.fused_score desc, h.id
               limit $5""",
            question, to_vector(vector), visitor, self._settings.lane_size, self._settings.rerank_size)
        hits = [Hit(id=r["id"], document_id=r["document_id"], document_name=r["document_name"], page=r["page"],
                    heading_path=r["heading_path"], content=r["content"], keyword_rank=r["keyword_rank"],
                    similarity_rank=r["similarity_rank"], fused_rank=i + 1) for i, r in enumerate(rows)]
        return hits, rows[0]["searched"] if rows else 0

    async def rerank(self, question: str, hits: list[Hit]) -> list[Hit]:
        scores = await self._reranker.score(question, [f"{' > '.join(h.heading_path)}\n{h.content}" for h in hits])
        for hit, score in zip(hits, scores, strict=True):
            hit.rerank_score = score
        ranked = sorted(hits, key=lambda h: (-h.rerank_score, h.fused_rank))
        for i, hit in enumerate(ranked):
            hit.rerank_rank = i + 1
        return ranked

    async def context(self, ranked: list[Hit]) -> list[Hit]:
        """What the language model reads: the best passages, and beside the first few their neighbours.

        Small passages are easy to find, but a long section is cut into several, and "for class B this is an hour"
        says nothing without the one before. Passages under another heading are about something else and stay out."""
        best = ranked[: self._settings.context_size]
        rows = await self._pool.fetch(
            """select near.id, near.document_id, near.page, near.heading_path, near.content,
                      best.id as beside, near.position < best.position as before
               from folio.passages best
               join folio.passages near on near.document_id = best.document_id and near.heading = best.heading
                 and near.position in (best.position - 1, best.position + 1)
               where best.id = any($1::uuid[])""", [h.id for h in best[: self._settings.neighbour_size]])
        beside = {(r["beside"], r["before"]): r for r in rows}
        known = {h.id: h for h in ranked}
        # Neighbours stand in reading order, each passage once.
        context: dict[UUID, Hit] = {}
        for hit in best:
            for row in (beside.get((hit.id, True)), None, beside.get((hit.id, False))):
                near = hit if row is None else known.get(row["id"]) or Hit(
                    id=row["id"], document_id=row["document_id"], document_name=hit.document_name, page=row["page"],
                    heading_path=row["heading_path"], content=row["content"], keyword_rank=None, similarity_rank=None)
                context.setdefault(near.id, near)
        return list(context.values())

    async def best_words(self, question: str, hit: Hit) -> str:
        """The two neighbouring sentences that fit the question best, or the one row of a table.

        A rule and its exception usually sit side by side. Two rows are about different things."""
        split = sentences(hit.content)
        names = columns(hit.content)
        pairs = split if names else [join(split[i : i + 2], hit.content) for i in range(max(1, len(split) - 1))]
        if len(pairs) == 1:
            return pairs[0]
        heading = " > ".join(hit.heading_path)
        scores = await self._reranker.score(question, ["\n".join(x for x in (heading, names, p) if x) for p in pairs])
        return pairs[scores.index(max(scores))]


def clear_winner(ranked: list[Hit]) -> Hit | None:
    """The best passage, if nothing else comes close. Two similar rules both score high, and then this is None."""
    if not ranked or ranked[0].rerank_score < CLEAR_SCORE:
        return None
    return ranked[0] if len(ranked) == 1 or ranked[1].rerank_score <= CLEAR_NEXT else None
