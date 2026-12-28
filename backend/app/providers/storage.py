import asyncio
import shutil
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol

import httpx

from app.core.errors import NotFound, ServiceUnavailable


# Under the 50 MB that Supabase's free plan allows per file.
PART_BYTES = 45 * 1024 * 1024
MAX_PARTS = 4
CHUNK = 256 * 1024


class FileStorage(Protocol):
    async def save(self, path: str, source: Path, content_type: str) -> None: ...

    async def load(self, path: str, size: int, start: int, end: int) -> AsyncIterator[bytes]:
        """The bytes from `start` up to, not including, `end`. Raises NotFound before the first of them."""
        ...

    async def delete(self, paths: list[str]) -> None: ...


def part_names(path: str, count: int) -> list[str]:
    """The first part keeps the plain name, so files that fit in one are stored as they are."""
    return [path, *(f"{path}.{n}" for n in range(2, count + 1))]


async def read_range(source: Path, start: int, length: int) -> AsyncIterator[bytes]:
    with source.open("rb") as file:
        file.seek(start)
        while length > 0 and (chunk := await asyncio.to_thread(file.read, min(CHUNK, length))):
            length -= len(chunk)
            yield chunk


class SupabaseStorage:
    def __init__(self, url: str, secret_key: str, bucket: str, client: httpx.AsyncClient):
        self._base = f"{url.rstrip('/')}/storage/v1"
        self._bucket = bucket
        self._client = client
        self._headers = {"apikey": secret_key}
        if not secret_key.startswith("sb_"):
            # Legacy service_role keys are JWTs and go in both headers. The newer sb_secret_ keys are
            # not, and Supabase rejects them as a bearer token.
            self._headers["Authorization"] = f"Bearer {secret_key}"

    async def ensure_bucket(self) -> None:
        response = await self._client.get(f"{self._base}/bucket/{self._bucket}", headers=self._headers)
        if response.status_code == 200:
            return
        created = await self._client.post(f"{self._base}/bucket", headers=self._headers,
                                          json={"id": self._bucket, "name": self._bucket, "public": False})
        created.raise_for_status()

    async def _send(self, method: str, url: str, **kwargs) -> httpx.Response:
        headers = {**self._headers, **kwargs.pop("headers", {})}
        try:
            return await self._client.request(method, url, headers=headers, timeout=120, **kwargs)
        except httpx.HTTPError as error:
            raise ServiceUnavailable("File storage can't be reached right now. Try again in a moment.") from error

    async def save(self, path: str, source: Path, content_type: str) -> None:
        size = source.stat().st_size
        for i, name in enumerate(part_names(path, _parts(size))):
            length = min(PART_BYTES, size - i * PART_BYTES)
            response = await self._send("POST", f"{self._base}/object/{self._bucket}/{name}",
                                        content=read_range(source, i * PART_BYTES, length),
                                        headers={"Content-Type": content_type, "Content-Length": str(length), "x-upsert": "true"})
            response.raise_for_status()

    async def load(self, path: str, size: int, start: int, end: int) -> AsyncIterator[bytes]:
        body = self._read(path, size, start, end)
        # Fetched here, so a missing file is still an error and not half an answer.
        first = await anext(body, b"")

        async def whole() -> AsyncIterator[bytes]:
            yield first
            async for chunk in body:
                yield chunk

        return whole()

    async def _read(self, path: str, size: int, start: int, end: int) -> AsyncIterator[bytes]:
        for i, name in enumerate(part_names(path, _parts(size))):
            offset = i * PART_BYTES
            first, last = max(start - offset, 0), min(end - offset, PART_BYTES)
            if first >= last:
                continue
            response = await self._open(name, first, last)
            try:
                async for chunk in response.aiter_bytes(CHUNK):
                    yield chunk
            finally:
                await response.aclose()

    async def _open(self, name: str, first: int, last: int) -> httpx.Response:
        request = self._client.build_request("GET", f"{self._base}/object/{self._bucket}/{name}", timeout=60,
                                             headers={**self._headers, "Range": f"bytes={first}-{last - 1}"})
        try:
            response = await self._client.send(request, stream=True)
        except httpx.HTTPError as error:
            raise ServiceUnavailable("File storage can't be reached right now. Try again in a moment.") from error
        if response.status_code >= 400:
            await response.aclose()
            if response.status_code in (400, 404):
                raise NotFound("The original file is no longer stored.")
            raise ServiceUnavailable("File storage can't be reached right now. Try again in a moment.")
        return response

    async def delete(self, paths: list[str]) -> None:
        # Names that don't exist are ignored, so there is no need to know how many parts each file had.
        names = [name for path in paths for name in part_names(path, MAX_PARTS)]
        for i in range(0, len(names), 500):
            (await self._send("DELETE", f"{self._base}/object/{self._bucket}", json={"prefixes": names[i : i + 500]})).raise_for_status()


def _parts(size: int) -> int:
    return max(1, -(-size // PART_BYTES))


class LocalStorage:
    """For working without Supabase. Not for Render, whose disk is wiped on every restart."""

    def __init__(self, root: Path):
        self._root = root

    async def save(self, path: str, source: Path, content_type: str) -> None:
        target = self._root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(shutil.copyfile, source, target)

    async def load(self, path: str, size: int, start: int, end: int) -> AsyncIterator[bytes]:
        if not (self._root / path).is_file():
            raise NotFound("The original file is no longer stored.")
        return read_range(self._root / path, start, end - start)

    async def delete(self, paths: list[str]) -> None:
        for path in paths:
            (self._root / path).unlink(missing_ok=True)
