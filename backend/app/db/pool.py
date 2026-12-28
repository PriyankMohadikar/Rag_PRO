import asyncpg


async def create_pool(database_url: str) -> asyncpg.Pool:
    return await asyncpg.create_pool(
        database_url,
        min_size=1,
        max_size=5,
        # Supabase's transaction pooler hands out a different connection per statement,
        # which breaks prepared statements. Without the cache, either pooler works.
        statement_cache_size=0,
        command_timeout=30,
    )


def to_vector(values: list[float]) -> str:
    """pgvector's text form, so no codec has to be registered on every pooled connection."""
    return "[" + ",".join(f"{v:.7g}" for v in values) + "]"
