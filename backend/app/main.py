import asyncio
import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import ask, documents, health
from app.core.config import Settings, get_settings
from app.core.container import Container, open_container
from app.core.errors import MemoraError, RateLimited

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None,
               open_services: Callable[[Settings], AbstractAsyncContextManager[Container]] = open_container) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with open_services(settings) as container:
            app.state.container = container
            await container.documents.fail_interrupted()
            # Before anyone is let in. On a small server, a first question that has to share the processor with
            # this takes many times longer.
            await _warm_up(container)
            tidying = asyncio.create_task(_keep_tidy(container))
            yield
            tidying.cancel()
            await asyncio.gather(tidying, return_exceptions=True)

    app = FastAPI(title="Memora", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_methods=["GET", "POST", "DELETE"],
                       allow_headers=["Content-Type", "X-Session-Id", "Range"], max_age=3600,
                       expose_headers=["Accept-Ranges", "Content-Length", "Content-Range"])

    @app.exception_handler(MemoraError)
    async def memora_error(_: Request, error: MemoraError) -> JSONResponse:
        headers = {"Retry-After": str(error.retry_after)} if isinstance(error, RateLimited) else None
        return JSONResponse({"detail": str(error)}, error.status_code, headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        # The UI shows `detail` to the visitor, so it has to be a sentence.
        too_long = any(e["type"] == "string_too_long" and "question" in e["loc"] for e in error.errors())
        return JSONResponse({"detail": "Questions can be up to 500 characters." if too_long else "The server didn’t understand that request."}, 422)

    for module in (documents, ask, health):
        app.include_router(module.router)
    return app


async def _warm_up(container: Container) -> None:
    try:
        await container.reranker.score("warm up", ["warm up"])
    except Exception:
        logger.exception("The reranker did not load")


async def _keep_tidy(container: Container) -> None:
    """At start and then hourly: a free server sleeps, so there is no fixed time to rely on."""
    while True:
        try:
            await container.sweep()
        except Exception:
            logger.exception("Could not delete expired data")
        await asyncio.sleep(3600)


app = create_app()
