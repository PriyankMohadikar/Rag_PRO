"""Fetches the reranker model at build time."""

import asyncio

from app.core.config import get_settings
from app.providers.rerank.flashrank_reranker import FlashRankReranker

if __name__ == "__main__":
    settings = get_settings()
    if settings.rerank_provider == "flashrank":
        asyncio.run(FlashRankReranker(settings.rerank_model, settings.model_cache_dir).score("ready", ["ready"]))
        print(f"{settings.rerank_model} is ready")
