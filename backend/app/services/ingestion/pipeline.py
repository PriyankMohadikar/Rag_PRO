import asyncio
import hashlib
import logging
from pathlib import Path, PurePath
from uuid import UUID, uuid4

from app.core.config import Settings
from app.core.errors import MemoraError, UploadProblem
from app.db.documents import DocumentStore, NewDocument
from app.providers.embeddings.gemini import Embedder
from app.providers.storage import FileStorage
from app.services.cache import AnswerCache

from .chunk import Chunk, chunk
from .extract import CONTENT_TYPES, check_upload, extract

logger = logging.getLogger(__name__)

EMBED_BATCH = 40


class IngestionService:
    """Upload, extract, split, embed, store. `submit` returns at once and the rest runs in the background."""

    def __init__(self, documents: DocumentStore, storage: FileStorage, embedder: Embedder, cache: AnswerCache,
                 settings: Settings):
        self._documents = documents
        self._storage = storage
        self._embedder = embedder
        self._cache = cache
        self._settings = settings
        # One document at a time keeps memory flat on a 512 MB server.
        self._turn = asyncio.Semaphore(1)
        self._running: dict[UUID, asyncio.Task] = {}

    async def submit(self, visitor: UUID, filename: str, source: Path) -> UUID:
        """Takes over `source` and deletes it when the document has been read."""
        try:
            limit = self._settings.max_uploads_per_session
            file_type, size = self._check(filename, source)
            if await self._documents.count_uploads(visitor) >= limit:
                raise UploadProblem(f"You can have {limit} documents of your own at a time. Remove one first.")
            if await self._documents.stored_bytes() + size > self._settings.max_stored_mb * 1024 * 1024:
                raise UploadProblem("This demo has no room for a file this size right now. Try a smaller one, or come back tomorrow.")
            document_id, path = await self._register(visitor, PurePath(filename).stem[:120], file_type, source)
        except BaseException:
            _discard(source)
            raise

        async def work() -> None:
            try:
                if await self._process(document_id, file_type, source, path):
                    await self._delete_files([path])
            finally:
                _discard(source)

        task = asyncio.create_task(work())
        self._running[document_id] = task
        task.add_done_callback(lambda _: self._running.pop(document_id, None))
        return document_id

    async def add_to_library(self, name: str, source: Path) -> bool:
        """Adds a shared document and waits for it. Returns False if it was already there and up to date."""
        file_type, _ = self._check(source.name, source)
        existing = await self._documents.library_status(await asyncio.to_thread(_sha256, source))
        if existing:
            document_id, status, model, path = existing
            if status == "ready" and model == self._embedder.model:
                return False
            await self._documents.delete_library(document_id)
            await self._storage.delete([path])
        document_id, path = await self._register(None, name, file_type, source)
        error = await self._process(document_id, file_type, source, path)
        if error:
            raise MemoraError(f"{name}: {error}")
        # Only now that the new edition can be read. The same name with other contents is the edition it replaces.
        await self._delete_files(await self._documents.delete_older_library(name, document_id))
        return True

    async def remove(self, visitor: UUID, document_id: UUID) -> bool:
        path = await self._documents.delete_upload(visitor, document_id)
        if path:
            # It may still be being read. Stop that first, or it would store the file again.
            if task := self._running.get(document_id):
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            await self._cache.forget(visitor)
            await self._delete_files([path])
        return path is not None

    async def sweep(self) -> None:
        """Deletes uploads whose time is up, files included."""
        await self._delete_files(await self._documents.delete_expired())
        await self._cache.sweep()

    async def close(self) -> None:
        tasks = list(self._running.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def _check(self, filename: str, source: Path) -> tuple[str, int]:
        with source.open("rb") as file:
            head = file.read(1024)
        size = source.stat().st_size
        return check_upload(filename, head, size, self._settings.max_upload_mb), size

    async def _register(self, visitor: UUID | None, name: str, file_type: str, source: Path) -> tuple[UUID, str]:
        document_id = uuid4()
        path = f"{visitor or 'library'}/{document_id}.{file_type}"
        await self._documents.create(NewDocument(
            id=document_id, session_id=visitor, name=name, file_type=file_type, size_bytes=source.stat().st_size,
            sha256=await asyncio.to_thread(_sha256, source), storage_path=path,
            ttl_hours=self._settings.upload_ttl_hours if visitor else None))
        return document_id, path

    async def _process(self, document_id: UUID, file_type: str, source: Path, path: str) -> str | None:
        """Returns what went wrong, or None."""
        try:
            # One at a time, because this is the step that takes memory.
            async with self._turn:
                extracted = await asyncio.to_thread(extract, file_type, source, self._settings.max_pages)
            await self._documents.start_reading(document_id, extracted.pages, extracted.text_pages)
            chunks = chunk("", extracted.lines)
            if not chunks:
                raise UploadProblem("No text found. Scanned pages need text recognition (OCR) first.")
            # Storing a large file can take minutes, so the text is indexed meanwhile.
            saving = asyncio.create_task(self._storage.save(path, source, CONTENT_TYPES[file_type]))
            try:
                await self._index(document_id, chunks)
                await saving
            finally:
                saving.cancel()
                await asyncio.gather(saving, return_exceptions=True)
            await self._documents.finish(document_id, self._embedder.model)
            return None
        except MemoraError as error:
            problem = str(error)
        except Exception:
            logger.exception("Could not read document %s", document_id)
            problem = "Something went wrong while reading this file. Try adding it again."
        await self._documents.fail(document_id, problem)
        return problem

    async def _index(self, document_id: UUID, chunks: list[Chunk]) -> None:
        for start in range(0, len(chunks), EMBED_BATCH):
            batch = chunks[start : start + EMBED_BATCH]
            vectors = await self._embedder.embed_passages([(" > ".join(c.heading_path), c.content) for c in batch])
            # The last page of a batch may continue in the next one, so it doesn't count as read yet.
            last = start + EMBED_BATCH >= len(chunks)
            await self._documents.add_passages(document_id, start, batch, vectors, batch[-1].page - (0 if last else 1))

    async def _delete_files(self, paths: list[str]) -> None:
        try:
            await self._storage.delete(paths)
        except Exception:
            # The database row is gone, so nobody can reach the file. Not worth failing a request over.
            logger.exception("Could not delete %d stored files", len(paths))


def _sha256(source: Path) -> str:
    with source.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _discard(source: Path) -> None:
    try:
        source.unlink(missing_ok=True)
    except OSError:
        # Windows won't delete a file that a cancelled reader still has open. It goes at the next start.
        logger.info("Left %s for the next start", source.name)
