from dataclasses import dataclass
from uuid import UUID

import asyncpg

from app.schemas.api import LibraryDocument
from app.services.ingestion.chunk import Chunk

from .pool import to_vector

_VISIBLE = "(session_id is null or session_id = $1) and (expires_at is null or expires_at > now())"


@dataclass
class NewDocument:
    id: UUID
    session_id: UUID | None
    name: str
    file_type: str
    size_bytes: int
    sha256: str
    storage_path: str
    ttl_hours: int | None


class DocumentStore:
    """Every query that serves a visitor takes their session id, so one can't reach another's uploads."""

    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    async def list_visible(self, visitor: UUID) -> list[LibraryDocument]:
        rows = await self._pool.fetch(
            f"select * from folio.documents where {_VISIBLE} order by (session_id is not null), created_at, name", visitor)
        return [_to_api(r) for r in rows]

    async def get(self, visitor: UUID, document_id: UUID) -> LibraryDocument | None:
        row = await self._pool.fetchrow(f"select * from folio.documents where {_VISIBLE} and id = $2", visitor, document_id)
        return _to_api(row) if row else None

    async def source(self, visitor: UUID, document_id: UUID) -> tuple[str, str, int, list[str] | None] | None:
        """Returns (file type, storage path, size, text pages)."""
        row = await self._pool.fetchrow(
            f"select file_type, storage_path, size_bytes, text_pages from folio.documents where {_VISIBLE} and id = $2", visitor, document_id)
        return tuple(row) if row else None

    async def count_uploads(self, visitor: UUID) -> int:
        return await self._pool.fetchval(
            "select count(*) from folio.documents where session_id = $1 and status <> 'failed' and expires_at > now()", visitor)

    async def stored_bytes(self) -> int:
        """What everybody's uploads take up together."""
        return await self._pool.fetchval(
            "select coalesce(sum(size_bytes), 0)::bigint from folio.documents where session_id is not null and status <> 'failed'")

    async def create(self, doc: NewDocument) -> None:
        await self._pool.execute(
            """insert into folio.documents (id, session_id, name, file_type, size_bytes, sha256, storage_path, expires_at)
               values ($1, $2, $3, $4, $5, $6, $7, now() + make_interval(hours => $8::int))""",
            doc.id, doc.session_id, doc.name, doc.file_type, doc.size_bytes, doc.sha256, doc.storage_path, doc.ttl_hours)

    async def start_reading(self, document_id: UUID, pages: int, text_pages: list[str] | None) -> None:
        await self._pool.execute("update folio.documents set status = 'reading', pages = $2, text_pages = $3 where id = $1",
                                 document_id, pages, text_pages)

    async def add_passages(self, document_id: UUID, start: int, chunks: list[Chunk], vectors: list[list[float]], pages_read: int) -> None:
        async with self._pool.acquire() as connection, connection.transaction():
            await connection.executemany(
                """insert into folio.passages (document_id, position, page, heading_path, heading, content, embedding)
                   values ($1, $2, $3, $4, $5, $6, $7::text::extensions.vector)""",
                [(document_id, start + i, c.page, c.heading_path, " > ".join(c.heading_path), c.content, to_vector(v))
                 for i, (c, v) in enumerate(zip(chunks, vectors, strict=True))])
            await connection.execute("update folio.documents set pages_read = $2 where id = $1", document_id, pages_read)

    async def finish(self, document_id: UUID, embedding_model: str) -> None:
        await self._pool.execute(
            "update folio.documents set status = 'ready', pages_read = pages, embedding_model = $2 where id = $1",
            document_id, embedding_model)

    async def fail(self, document_id: UUID, error: str) -> None:
        async with self._pool.acquire() as connection, connection.transaction():
            await connection.execute("delete from folio.passages where document_id = $1", document_id)
            await connection.execute("update folio.documents set status = 'failed', error = $2 where id = $1", document_id, error)

    async def fail_interrupted(self) -> None:
        """A restart loses whatever was being read. Without this, those uploads would say 'reading' for ever."""
        await self._pool.execute(
            """update folio.documents set status = 'failed', error = 'The server restarted while reading this. Add it again.'
               where status in ('queued', 'reading') and session_id is not null""")

    async def delete_upload(self, visitor: UUID, document_id: UUID) -> str | None:
        """Returns the storage path of what was deleted. Library documents never match."""
        return await self._pool.fetchval("delete from folio.documents where id = $1 and session_id = $2 returning storage_path",
                                         document_id, visitor)

    async def delete_expired(self) -> list[str]:
        rows = await self._pool.fetch("delete from folio.documents where expires_at <= now() returning storage_path")
        return [r["storage_path"] for r in rows]

    async def library_status(self, sha256: str) -> tuple[UUID, str, str | None, str] | None:
        """Returns (id, status, embedding model, storage path) of a library document."""
        row = await self._pool.fetchrow(
            "select id, status, embedding_model, storage_path from folio.documents where session_id is null and sha256 = $1", sha256)
        return tuple(row) if row else None

    async def delete_older_library(self, name: str, keep: UUID) -> list[str]:
        rows = await self._pool.fetch(
            "delete from folio.documents where session_id is null and name = $1 and id <> $2 returning storage_path", name, keep)
        return [r["storage_path"] for r in rows]

    async def delete_library(self, document_id: UUID) -> None:
        await self._pool.execute("delete from folio.documents where id = $1 and session_id is null", document_id)


def _to_api(row: asyncpg.Record) -> LibraryDocument:
    return LibraryDocument(
        id=row["id"], name=row["name"], file_type=row["file_type"], origin="yours" if row["session_id"] else "library",
        size_bytes=row["size_bytes"], pages=row["pages"], pages_read=row["pages_read"], status=row["status"], error=row["error"])
