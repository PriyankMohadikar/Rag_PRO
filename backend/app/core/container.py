"""Builds everything the API needs, once, and takes it apart again at shutdown."""

import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import asyncpg
import httpx

from app.db.documents import DocumentStore
from app.db.pool import create_pool
from app.providers.embeddings.gemini import Embedder, GeminiEmbedder
from app.providers.llm.router import ModelRouter, build_routers
from app.providers.rerank.base import Reranker
from app.providers.rerank.flashrank_reranker import FlashRankReranker
from app.providers.rerank.jina_reranker import JinaReranker
from app.providers.storage import FileStorage, LocalStorage, SupabaseStorage
from app.services.assistant import Assistant
from app.services.cache import AnswerCache
from app.services.ingestion.pipeline import IngestionService
from app.services.limits import RateLimiter
from app.services.retrieval.search import Retriever

from .config import Settings


@dataclass
class Container:
    settings: Settings
    pool: asyncpg.Pool
    documents: DocumentStore
    storage: FileStorage
    reranker: Reranker
    ingestion: IngestionService
    assistant: Assistant
    limits: RateLimiter

    async def sweep(self) -> None:
        """Deletes everything that has outlived its purpose."""
        await self.ingestion.sweep()
        await self.limits.sweep()


def assemble(settings: Settings, pool: asyncpg.Pool, storage: FileStorage, embedder: Embedder, reranker: Reranker,
             answer_router: ModelRouter, rewrite_router: ModelRouter) -> Container:
    documents = DocumentStore(pool)
    # A local model's answers are kept apart, so they are never served by the public site and the other way round.
    made_with = f"{embedder.model}|{settings.local_llm_model}" if settings.local_llm_model else embedder.model
    cache = AnswerCache(pool, made_with, settings.cache_threshold)
    return Container(
        settings=settings, pool=pool, documents=documents, storage=storage, reranker=reranker,
        ingestion=IngestionService(documents, storage, embedder, cache, settings),
        assistant=Assistant(Retriever(pool, embedder, reranker, settings), cache, answer_router, rewrite_router, settings),
        limits=RateLimiter(pool, settings))


@asynccontextmanager
async def open_container(settings: Settings) -> AsyncIterator[Container]:
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not set. Copy backend/.env.example to backend/.env and fill it in.")
    # Whatever a stopped server was still reading.
    shutil.rmtree(settings.temp_dir, ignore_errors=True)
    async with httpx.AsyncClient() as http:
        storage: FileStorage = LocalStorage(settings.local_storage_dir)
        if settings.supabase_url and settings.supabase_secret_key:
            storage = SupabaseStorage(settings.supabase_url, settings.supabase_secret_key, settings.storage_bucket, http)
        reranker: Reranker = (
            JinaReranker(settings.jina_api_key, http) if settings.rerank_provider == "jina"
            else FlashRankReranker(settings.rerank_model, settings.model_cache_dir))
        embedder = GeminiEmbedder(settings.gemini_api_key, settings.embedding_model, settings.embedding_dimensions, http)
        pool = await create_pool(settings.database_url)
        container = assemble(settings, pool, storage, embedder, reranker, *build_routers(settings, http))
        try:
            yield container
        finally:
            await container.ingestion.close()
            await pool.close()
