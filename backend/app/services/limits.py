"""Rate limits per network address, kept in the database so a restart doesn't reset them."""

import hashlib
import hmac
import ipaddress
from dataclasses import dataclass
from typing import Literal

import asyncpg

from app.core.config import Settings
from app.core.errors import RateLimited


@dataclass(frozen=True)
class Rule:
    name: str
    seconds: int
    limit: int
    message: str


class RateLimiter:
    def __init__(self, pool: asyncpg.Pool, settings: Settings):
        self._pool = pool
        # Only has to be secret and survive a restart.
        self._secret = hashlib.sha256(f"rate-limits:{settings.database_url}".encode()).digest()
        s = settings
        self._rules = {
            "ask": [
                Rule("ask-minute", 60, s.questions_per_minute, "That’s a lot of questions at once. Wait a minute and ask again."),
                Rule("ask-day", 86400, s.questions_per_day,
                     f"This free demo answers {s.questions_per_day} questions a day from one network. Come back tomorrow."),
            ],
            "upload": [
                Rule("upload-day", 86400, s.uploads_per_day,
                     f"This free demo reads {s.uploads_per_day} files a day from one network. Come back tomorrow."),
            ],
        }

    async def spend(self, action: Literal["ask", "upload"], address: str) -> None:
        """Counts one use, or raises RateLimited."""
        who = hmac.new(self._secret, _network(address).encode(), hashlib.sha256).hexdigest()[:32]
        for rule in self._rules[action]:
            row = await self._pool.fetchrow(
                """insert into folio.rate_counters (bucket, window_start)
                   values ($1, to_timestamp(floor(extract(epoch from now()) / $2::int) * $2::int))
                   on conflict (bucket, window_start) do update set used = folio.rate_counters.used + 1
                   returning used, ceil(extract(epoch from window_start) + $2::int - extract(epoch from now()))::int as resets_in""",
                f"{rule.name}:{who}", rule.seconds)
            if row["used"] > rule.limit:
                raise RateLimited(rule.message, row["resets_in"])

    async def sweep(self) -> None:
        await self._pool.execute("delete from folio.rate_counters where window_start < now() - interval '2 days'")


def _network(address: str) -> str:
    """One home or office usually holds a whole IPv6 /64, so its addresses count as one."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return str(ip)
