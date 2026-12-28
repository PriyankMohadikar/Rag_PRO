import asyncio
import re
import shutil
from uuid import UUID, uuid4

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse
from starlette.datastructures import UploadFile

from app.api.deps import ClientAddress, Services, Visitor
from app.core.errors import NotFound, UploadProblem
from app.schemas.api import LibraryDocument, TextSource

router = APIRouter(prefix="/documents", tags=["documents"])

GONE = "This document is no longer in the library."
# Room for the multipart wrapping around the file.
FORM_OVERHEAD = 16 * 1024

_UPLOAD_FORM = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object", "required": ["file"], "properties": {"file": {"type": "string", "format": "binary"}}}}}}}


@router.get("")
async def list_documents(services: Services, visitor: Visitor) -> list[LibraryDocument]:
    return await services.documents.list_visible(visitor)


@router.post("", status_code=202, openapi_extra=_UPLOAD_FORM)
async def upload_document(request: Request, services: Services, visitor: Visitor, address: ClientAddress) -> LibraryDocument:
    # The size is checked before the body is read, so a huge upload can't fill the server's disk.
    max_mb = services.settings.max_upload_mb
    length = request.headers.get("content-length", "")
    if not length.isdigit() or int(length) > max_mb * 1024 * 1024 + FORM_OVERHEAD:
        raise UploadProblem(f"This file is over {max_mb} MB. Try a smaller one.")
    await services.limits.spend("upload", address)
    async with request.form(max_files=1, max_fields=1) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile) or not file.filename:
            raise UploadProblem("No file was sent.")
        # Out of the form's own temporary file, which is gone once this request ends.
        waiting = services.settings.temp_dir / uuid4().hex
        waiting.parent.mkdir(parents=True, exist_ok=True)
        with waiting.open("wb") as target:
            await asyncio.to_thread(shutil.copyfileobj, file.file, target, 1024 * 1024)
        document_id = await services.ingestion.submit(visitor, file.filename, waiting)
    document = await services.documents.get(visitor, document_id)
    if not document:
        raise NotFound(GONE)
    return document


@router.get("/{document_id}")
async def get_document(document_id: UUID, services: Services, visitor: Visitor) -> LibraryDocument:
    document = await services.documents.get(visitor, document_id)
    if not document:
        raise NotFound(GONE)
    return document


@router.get("/{document_id}/source", response_model=TextSource)
async def get_source(document_id: UUID, request: Request, services: Services, visitor: Visitor):
    """A PDF can be asked for in ranges, so opening one page of a large file doesn't download all of it."""
    source = await services.documents.source(visitor, document_id)
    if not source:
        raise NotFound(GONE)
    file_type, path, size, text_pages = source
    if file_type == "pdf":
        headers = {"Cache-Control": "private, max-age=3600", "Accept-Ranges": "bytes"}
        start, end, status = 0, size, 200
        if asked := re.fullmatch(r"bytes=(\d+)-(\d*)", request.headers.get("range", "")):
            start, end, status = int(asked[1]), min(size, int(asked[2]) + 1 if asked[2] else size), 206
            if start >= end:
                return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
            headers["Content-Range"] = f"bytes {start}-{end - 1}/{size}"
        return StreamingResponse(await services.storage.load(path, size, start, end), status, media_type="application/pdf",
                                 headers={**headers, "Content-Length": str(end - start)})
    return TextSource(pages=text_pages or [])


@router.delete("/{document_id}", status_code=204)
async def delete_document(document_id: UUID, services: Services, visitor: Visitor) -> None:
    if not await services.ingestion.remove(visitor, document_id):
        raise NotFound(GONE)
