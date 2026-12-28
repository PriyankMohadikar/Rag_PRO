import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import asyncpg
import httpx
import pgserver
import pytest

from app.core.config import BACKEND_DIR, REPO_DIR, Settings
from app.core.container import Container, assemble
from app.db.migrate import migrate
from app.db.pool import create_pool
from app.main import create_app
from app.providers.llm.router import ModelRouter
from app.providers.rerank.flashrank_reranker import FlashRankReranker
from app.providers.storage import LocalStorage

from .fakes import ScriptedModel, WordEmbedder

SAMPLES = REPO_DIR / "sample-docs"
# It logs while Python exits, after pytest has closed the output.
logging.getLogger("pgserver").setLevel(logging.WARNING)


@pytest.fixture(scope="session")
async def database_url():
    """A real Postgres with pgvector, kept in .pgdata between runs because creating one is slow."""
    server = pgserver.get_server(BACKEND_DIR / ".pgdata")
    admin = await asyncpg.connect(server.get_uri())
    name = f"test_{uuid.uuid4().hex[:8]}"
    await admin.execute(f"create database {name}")
    url = server.get_uri(name)
    connection = await asyncpg.connect(url)
    assert await migrate(connection) and not await migrate(connection), "migrations run once"
    await connection.close()
    yield url
    await admin.execute(f"drop database {name} with (force)")
    await admin.close()
    server.cleanup()


@pytest.fixture(scope="session")
async def services(database_url, tmp_path_factory) -> Container:
    settings = Settings(_env_file=None, database_url=database_url, trusted_proxies=1, max_upload_mb=5,
                        temp_dir=Path(tmp_path_factory.mktemp("uploads")))
    pool = await create_pool(database_url)
    container = assemble(
        settings, pool, LocalStorage(Path(tmp_path_factory.mktemp("files"))), WordEmbedder(),
        FlashRankReranker(settings.rerank_model, settings.model_cache_dir), ModelRouter([]), ModelRouter([]))
    for path in sorted(SAMPLES.glob("*.pdf")):
        assert await container.ingestion.add_to_library(path.stem, path)
    yield container
    await container.ingestion.close()
    await pool.close()


@pytest.fixture
def models(services):
    """Sets what the language models will say: models(answer=[...], rewrite=[...])."""

    def script(answer=("{}",), rewrite=("UNCLEAR",)):
        writer, rewriter = ScriptedModel(*answer), ScriptedModel(*rewrite)
        services.assistant._answer_router = ModelRouter([writer])
        services.assistant._rewrite_router = ModelRouter([rewriter])
        return writer, rewriter

    script()
    return script


@pytest.fixture
async def api(services):
    # The library's answers are shared between visitors, so one test's would turn up in the next.
    await services.pool.execute("delete from folio.answer_cache")

    @asynccontextmanager
    async def ready(_):
        yield services

    app = create_app(services.settings, ready)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test",
                                     headers={
            "X-Session-Id": str(uuid.uuid4()), "X-Forwarded-For": str(uuid.uuid4())}) as client:
            yield client
