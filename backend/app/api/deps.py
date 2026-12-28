import logging
from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request

from app.core.container import Container

logger = logging.getLogger(__name__)


def get_container(request: Request) -> Container:
    return request.app.state.container


Services = Annotated[Container, Depends(get_container)]


@lru_cache
def _advise(entries: int) -> None:
    """Logged once per count. Without this setting, everybody behind the proxy shares one rate limit."""
    logger.warning("X-Forwarded-For has %d entries. If this was an ordinary request of yours, set TRUSTED_PROXIES=%d.", entries, entries)


def client_address(request: Request, services: Services) -> str:
    hops = services.settings.trusted_proxies
    chain = [a.strip() for a in ",".join(request.headers.getlist("x-forwarded-for")).split(",") if a.strip()]
    if not hops and chain:
        _advise(len(chain))
    if hops and len(chain) >= hops:
        return chain[-hops]
    return request.client.host if request.client else "unknown"


ClientAddress = Annotated[str, Depends(client_address)]
# An anonymous id the browser makes up. It is the only thing guarding a visitor's uploads, so it must be a full UUID.
Visitor = Annotated[UUID, Header(alias="X-Session-Id")]
