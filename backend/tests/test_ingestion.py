import json

import docx
import httpx
import pytest

from app.core.errors import NotFound, ServiceUnavailable, UploadProblem
from app.providers import storage as storage_module
from app.providers.embeddings import gemini
from app.providers.storage import SupabaseStorage
from app.services.ingestion.chunk import MAX_WORDS, chunk
from app.services.ingestion.extract import Line, check_upload, extract

from .conftest import SAMPLES


def test_samples_split_at_their_headings():
    extracted = extract("pdf", SAMPLES / "employee-handbook.pdf", 30)
    chunks = {c.heading_path[-1]: c for c in chunk("Handbook", extracted.lines)}
    notice = chunks["4.2 Notice after probation"]
    assert notice.heading_path[0].startswith("4.") and notice.page > 1
    assert not any("Edition 7" in c.content for c in chunks.values() if c.page > 1), "running heads are left out"


def test_long_sections_are_split_between_sentences():
    text = " ".join(f"Sentence number {i} has exactly seven words." for i in range(60))
    chunks = chunk("Doc", [Line(text, 10, 1)])
    assert len(chunks) > 1 and all(len(c.content.split()) <= MAX_WORDS and c.content.endswith(".") for c in chunks)
    assert " ".join(c.content for c in chunks) == text


def test_bold_lines_the_size_of_the_text_are_headings():
    body = "This sentence is long enough to count as the body of the page."
    chunks = chunk("Doc", [
        Line("Table of Contents", 18, 1), Line("1. Aims and scope of the study 3", 10, 1),
        Line("Honesty", 10, 1, bold=True), Line(body, 10, 1),
        Line("Privacy and consent", 10, 1, bold=True), Line(body, 10, 1), Line(body, 10, 1)])
    assert [c.heading_path[-1] for c in chunks][-2:] == ["Honesty", "Privacy and consent"]


def test_word_files_keep_headings_and_tables(tmp_path):
    document = docx.Document()
    document.add_heading("Garden rules", 1)
    document.add_paragraph("The garden gate closes at nine in the evening.")
    table = document.add_table(1, 2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Watering", "Tuesdays and Fridays after six"
    document.save(str(tmp_path / "a.docx"))
    extracted = extract("docx", tmp_path / "a.docx", 30)
    [only] = chunk("Doc", extracted.lines)
    assert only.heading_path == ["Garden rules"] and "Tuesdays and Fridays" in only.content
    assert "gate closes" in extracted.text_pages[0]


@pytest.mark.parametrize(("name", "data", "message"), [
    ("a.exe", b"x", "PDF, DOCX"), ("a.pdf", b"", "empty"), ("a.pdf", b"hello", "isn’t a PDF"),
    ("a.docx", b"hello", "isn’t a Word"), ("a.txt", b"x" * (5 * 1024 * 1024 + 1), "over 5 MB"),
])
def test_bad_files_are_refused_with_a_reason(name, data, message):
    with pytest.raises(UploadProblem, match=message):
        check_upload(name, data[:1024], len(data), 5)


@pytest.mark.parametrize(("kind", "data", "message"), [
    ("pdf", b"%PDF-1.7 broken", "could not be opened"), ("docx", b"PK broken", "could not be opened"),
])
def test_damaged_files_are_refused(kind, data, message, tmp_path):
    (tmp_path / "a").write_bytes(data)
    with pytest.raises(UploadProblem, match=message):
        extract(kind, tmp_path / "a", 30)


def test_too_many_pages():
    with pytest.raises(UploadProblem, match="4 pages. The limit is 3"):
        extract("pdf", SAMPLES / "employee-handbook.pdf", 3)


def test_text_that_cannot_fit_is_refused_before_it_is_read(tmp_path):
    (tmp_path / "a").write_bytes(b"x" * (3 * 1500 * 4 + 1))
    with pytest.raises(UploadProblem, match="more text than 3 pages"):
        extract("txt", tmp_path / "a", 3)


async def test_large_files_are_stored_in_parts_and_come_back_whole(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_module, "PART_BYTES", 1000)
    kept: dict[str, bytes] = {}

    async def supabase(request: httpx.Request) -> httpx.Response:
        name = request.url.path.split("/bucket/", 1)[-1]
        if request.method == "POST":
            kept[name] = await request.aread()
            assert request.headers["content-length"] == str(len(kept[name])) and "transfer-encoding" not in request.headers
        elif request.method == "DELETE":
            for gone in json.loads(request.content)["prefixes"]:
                kept.pop(gone, None)
        elif name not in kept:
            return httpx.Response(404)
        else:
            first, last = map(int, request.headers["range"][6:].split("-"))
            return httpx.Response(206, content=kept[name][first : last + 1])
        return httpx.Response(200, json={})

    data = bytes(i % 251 for i in range(2500))
    (tmp_path / "a").write_bytes(data)
    async with httpx.AsyncClient(transport=httpx.MockTransport(supabase)) as client:
        storage = SupabaseStorage("https://x", "sb_secret_x", "bucket", client)
        await storage.save("v/a.pdf", tmp_path / "a", "application/pdf")
        assert [len(v) for v in kept.values()] == [1000, 1000, 500]
        assert b"".join([c async for c in await storage.load("v/a.pdf", 2500, 0, 2500)]) == data
        assert b"".join([c async for c in await storage.load("v/a.pdf", 2500, 900, 2100)]) == data[900:2100]
        await storage.delete(["v/a.pdf"])
        assert not kept
        with pytest.raises(NotFound):
            await storage.load("v/a.pdf", 2500, 0, 2500)


async def test_embedding_waits_for_the_minute_quota_but_not_for_the_daily_one(monkeypatch):
    waited = []

    async def sleep(seconds):
        waited.append(seconds)

    monkeypatch.setattr(gemini.asyncio, "sleep", sleep)
    good = httpx.Response(200, json={"embeddings": [{"values": [0.1, 0.2]}]})
    minute = httpx.Response(429, text='{"error": {"details": [{"quotaId": "PerMinute"}, {"retryDelay": "30s"}]}}')
    replies = [minute, good, minute, httpx.Response(429, text='{"quotaId": "EmbedPerDay"}')]
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: replies.pop(0))) as client:
        embedder = gemini.GeminiEmbedder("key", "m", 2, client)
        assert await embedder.embed_passages([("h", "t")]) == [[0.1, 0.2]] and waited == [31]
        with pytest.raises(ServiceUnavailable, match="few minutes"):
            await embedder.embed_question("q")
        with pytest.raises(ServiceUnavailable, match="tomorrow"):
            await embedder.embed_passages([("h", "t")])
