from dataclasses import dataclass
from uuid import UUID

import asyncpg

from app.core.config import Settings
from app.db.pool import to_vector
from app.providers.embeddings.gemini import Embedder
from app.providers.rerank.base import Reranker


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
    fused_rank: int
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
