import json

import docx
import httpx
import pytest

from app.core.errors import NotFound, ServiceUnavailable, UploadProblem
from app.providers import storage as storage_module
from app.providers.embeddings import gemini
from app.providers.storage import SupabaseStorage
from app.services.ingestion.chunk import COLUMNS, MAX_WORDS, chunk, sentences
from app.services.ingestion.extract import CELL, Line, check_upload, extract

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


def test_a_bar_in_the_text_is_not_a_table():
    text = "Home | About | Help. " + " ".join(f"Sentence number {i} has exactly seven words." for i in range(40))
    assert all(len(c.content.split()) <= MAX_WORDS for c in chunk("Doc", [Line(text, 10, 1)]))


def test_bold_lines_the_size_of_the_text_are_headings():
    body = "This sentence is long enough to count as the body of the page."
    chunks = chunk("Doc", [
        Line("Table of Contents", 18, 1), Line("1. Aims and scope of the study 3", 10, 1),
        Line("Honesty", 10, 1, bold=True), Line(body, 10, 1),
        Line("Privacy and consent", 10, 1, bold=True), Line(body, 10, 1), Line(body, 10, 1)])
    assert [c.heading_path[-1] for c in chunks][-2:] == ["Honesty", "Privacy and consent"]


class Drawing:
    """A PDF page drawn by hand, because the tests have no PDF writer."""

    def __init__(self):
        self.ops: list[str] = []

    def text(self, x, y, value, size=11.0):
        value = value.replace("(", r"\(").replace(")", r"\)")
        self.ops.append(f"BT /F1 {size} Tf {x} {y} Td ({value}) Tj ET")

    def table(self, x, y, width, rows, size=9.0, lines=True):
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                if lines:
                    self.ops.append(f"{x + c * width} {y - r * 20} {width} 20 re S")
                self.text(x + c * width + 5, y - r * 20 + 6, cell, size)


def write_pdf(path, *pages: Drawing):
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, page in enumerate(pages):
        stream = "\n".join(page.ops)
        objects += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {5 + 2 * i} 0 R /Resources << /Font << /F1 3 0 R >> >> >>",
                    f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream"]
    out, places = "%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        places.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n"
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{p:010} 00000 n \n" for p in places)
    path.write_text(out + f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF", "latin-1")


BATTERIES = [["Battery", "Lasts", "Cost"], ["Lithium", "4,000 cycles", "High"], ["Flow", "15,000 cycles", "Higher"]]
PROSE = "Storage keeps the grid steady when the wind drops and the sun goes down."


def page_with_table(rows, number, lines=True) -> Drawing:
    page = Drawing()
    page.text(50, 780, PROSE)
    page.table(50, 700, 120, rows, lines=lines)
    page.text(50, 600, PROSE)
    page.text(50, 30, f"Energy notes, page {number}", 8)
    return page


def test_tables_keep_their_rows_and_column_names(tmp_path):
    write_pdf(tmp_path / "a.pdf", page_with_table(BATTERIES, 1), page_with_table([["Sodium", "3,000 cycles", "Low"], ["Lead", "500 cycles", "Low"]], 2))
    chunks = chunk("Doc", extract("pdf", tmp_path / "a.pdf", 30).lines)
    first, second = [c.content for c in chunks if CELL in c.content]
    assert first == f"{COLUMNS}Battery | Lasts | Cost\nLithium | 4,000 cycles | High\nFlow | 15,000 cycles | Higher"
    assert sentences(first) == ["Lithium | 4,000 cycles | High", "Flow | 15,000 cycles | Higher"], "the names prove nothing"
    assert second.startswith("Sodium"), "a table after other text is not the rest of the one before"
    assert not any("Energy notes" in c.content for c in chunks), "running feet are left out"


def test_a_table_goes_on_over_the_page(tmp_path):
    first, second = Drawing(), Drawing()
    first.text(50, 780, PROSE)
    first.table(50, 100, 120, BATTERIES)
    second.table(50, 780, 120, [["Sodium", "3,000 cycles", "Low"], ["Lead", "500 cycles", "Low"]])
    second.text(50, 600, PROSE)
    write_pdf(tmp_path / "a.pdf", first, second)
    rest = [c for c in chunk("Doc", extract("pdf", tmp_path / "a.pdf", 30).lines) if CELL in c.content][-1]
    assert rest.page == 2 and rest.content.startswith(f"{COLUMNS}Battery | Lasts | Cost\nSodium | 3,000 cycles")


def test_small_text_is_kept_when_no_lines_are_drawn(tmp_path):
    write_pdf(tmp_path / "a.pdf", page_with_table(BATTERIES, 1, lines=False))
    assert "Flow 15,000 cycles Higher" in " ".join(c.content for c in chunk("Doc", extract("pdf", tmp_path / "a.pdf", 30).lines))


def test_powers_stay_in_their_line(tmp_path):
    page = Drawing()
    page.text(50, 700, "A mole holds 6.022 x 10")
    page.text(168.2, 705, "23", 7)
    page.text(179, 700, "particles of any kind of matter.")
    write_pdf(tmp_path / "a.pdf", page)
    [only] = chunk("Doc", extract("pdf", tmp_path / "a.pdf", 30).lines)
    assert only.content == "A mole holds 6.022 x 10^23 particles of any kind of matter."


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


def test_word_tables_name_their_columns(tmp_path):
    document = docx.Document()
    table = document.add_table(3, 3)
    for row, values in zip(table.rows, [["Tool", "Loan", "Fee"], ["Spade", "3 days", "None"], ["Mower", "1 day", "None"]], strict=True):
        for cell, value in zip(row.cells, values, strict=True):
            cell.text = value
    document.save(str(tmp_path / "a.docx"))
    extracted = extract("docx", tmp_path / "a.docx", 30)
    [only] = chunk("Doc", extracted.lines)
    assert only.content == f"{COLUMNS}Tool | Loan | Fee\nSpade | 3 days | None\nMower | 1 day | None"
    assert "Mower | 1 day | None" in extracted.text_pages[0], "the viewer finds the row it is asked to mark"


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
