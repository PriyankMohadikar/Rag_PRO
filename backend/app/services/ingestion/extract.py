"""Turns an uploaded file into lines of text that know their page and their size."""

import ctypes
import re
import threading
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePath

import docx
import docx.table
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from app.core.errors import UploadProblem

from .tables import Table, find_tables

FILE_TYPES = {".pdf": "pdf", ".docx": "docx", ".txt": "txt", ".md": "md"}
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain", "md": "text/markdown",
}
BODY_SIZE = 10.0
# Between the cells of a row. The viewer skips it when it looks for a quote on the page.
CELL = " | "
TEXT_PAGE_CHARS = 1500
# A .docx is a zip that could unpack to far more than its size. Its text is parsed in memory, which takes
# many times the space, so that part is held to less than the pictures.
MAX_UNPACKED_BYTES = 250 * 1024 * 1024
MAX_UNPACKED_TEXT_BYTES = 40 * 1024 * 1024

# PDFium is not thread safe.
_pdfium_lock = threading.Lock()


@dataclass
class Line:
    text: str
    size: float
    page: int
    heading_depth: int | None = None
    bold: bool = False
    # Set for a row of a table.
    cells: list[str] | None = None
    names_columns: bool = False


@dataclass
class Extracted:
    lines: list[Line]
    pages: int
    # What the viewer shows when the format has no pages of its own.
    text_pages: list[str] | None = None


def check_upload(filename: str, head: bytes, size: int, max_mb: int) -> str:
    """`head` is the first kilobyte. Returns the file type, or raises UploadProblem saying what to do."""
    file_type = FILE_TYPES.get(PurePath(filename).suffix.lower())
    if not file_type:
        raise UploadProblem("Add a PDF, DOCX, TXT or MD file.")
    if not size:
        raise UploadProblem("This file is empty.")
    if size > max_mb * 1024 * 1024:
        raise UploadProblem(f"This file is over {max_mb} MB. Try a smaller one.")
    if file_type == "pdf" and b"%PDF-" not in head:
        raise UploadProblem("This isn’t a PDF, whatever its name says.")
    if file_type == "docx" and not head.startswith(b"PK"):
        raise UploadProblem("This isn’t a Word document, whatever its name says.")
    return file_type


def extract(file_type: str, source: Path, max_pages: int) -> Extracted:
    if file_type == "pdf":
        return _extract_pdf(source, max_pages)
    if file_type == "docx":
        lines = _docx_lines(source)
    else:
        # Up to four bytes a letter. Past that it can't fit, and reading it all would only take memory.
        if source.stat().st_size > max_pages * TEXT_PAGE_CHARS * 4:
            raise UploadProblem(f"This file has more text than {max_pages} pages hold. Split it into smaller files.")
        lines = _text_lines(source.read_text("utf-8-sig", errors="replace"))
    result = _paginate(lines)
    if result.pages > max_pages:
        raise UploadProblem(f"This file runs to {result.pages} pages. The limit is {max_pages}.")
    return result


def _extract_pdf(source: Path, max_pages: int) -> Extracted:
    with _pdfium_lock:
        try:
            pdf = pdfium.PdfDocument(source)
        except pdfium.PdfiumError as error:
            raise UploadProblem("This file could not be opened. It may be damaged or password-protected.") from error
        try:
            total = len(pdf)
            if total > max_pages:
                raise UploadProblem(f"This PDF has {total} pages. The limit is {max_pages}.")
            lines: list[Line] = []
            for i in range(total):
                page = pdf[i]
                text = page.get_textpage()
                lines += _pdf_lines(page, text, i + 1)
                text.close()
                page.close()
            return Extracted(lines, total)
        finally:
            pdf.close()


def _pdf_lines(page: pdfium.PdfPage, text: pdfium.PdfTextPage, number: int) -> list[Line]:
    count = text.count_chars()
    tables = [t for t in find_tables(page) if _holds_a_table(t, text, count)]
    lines: list[Line] = []
    run = _Run(text)
    cells: dict[tuple[int, int], _Run] = {}
    open_table: Table | None = None

    def flush():
        if value := run.value():
            # A label at the start of a sentence is often bold too, so both ends of the line have to be.
            lines.append(Line(value, run.size(), number, bold=run.bold()))
        run.clear()

    def close_table():
        nonlocal open_table
        if open_table:
            lines.extend(_table_lines(open_table, cells, number))
            cells.clear()
            open_table = None

    for i in range(count):
        code = pdfium_c.FPDFText_GetUnicode(text, i)
        # PDFium marks a hyphen at a line end with U+0002 or U+FFFE.
        char = "-" if code in (2, 0xFFFE) else chr(code) if code else ""
        if not char.strip():
            # Spaces and line ends have no place of their own on the page. The next letter settles what they meant.
            for each in (run, *cells.values()):
                each.gap = each.gap or ("\n" if code in (10, 13) else " ")
            continue
        size = _glyph_size(text, i)
        at, cell = _place(tables, text, i)
        if at:
            if at is not open_table:
                flush()
                close_table()
                open_table = at
            cells.setdefault(cell, _Run(text)).add(i, char, size)
            continue
        close_table()
        if run.gap == "\n" and not run.carries_on(i, size):
            flush()
        run.add(i, char, size)
    flush()
    close_table()
    return lines


class _Run:
    """Letters that belong together: a line, or a cell of a table."""

    def __init__(self, text: pdfium.PdfTextPage):
        self._text = text
        self.clear()

    def clear(self) -> None:
        self._chars: list[str] = []
        self._sizes: dict[float, int] = {}
        self._first = self._last = -1
        self.gap = ""

    def value(self) -> str:
        return clean("".join(self._chars))

    def size(self) -> float:
        return max(self._sizes, key=lambda s: self._sizes[s]) if self._sizes else 0.0

    def bold(self) -> bool:
        return self._last >= 0 and _is_bold(self._text, self._first) and _is_bold(self._text, self._last)

    def carries_on(self, i: int, size: float) -> bool:
        """Whether a letter sits right behind the last one. PDFium also ends a line where a formula steps up or down."""
        if self._last < 0:
            return False
        _, bottom, right, top = self._text.get_charbox(self._last, loose=True)
        left, low, _, high = self._text.get_charbox(i, loose=True)
        em = max(size, self.size())
        return -0.3 * em < left - right < 0.6 * em and min(top, high) - max(bottom, low) > 0.2 * min(top - bottom, high - low)

    def add(self, i: int, char: str, size: float) -> None:
        if self.gap and self._chars:
            touching = False
            if self.gap == "\n" and self.carries_on(i, size):
                touching = self._text.get_charbox(i, loose=True)[0] - self._text.get_charbox(self._last, loose=True)[2] < 0.2 * size
            if not touching:
                self._chars.append(" ")
        self.gap = ""
        if self._raised(i, char, size):
            self._chars.append("^")
        self._chars.append(char)
        self._sizes[size] = self._sizes.get(size, 0) + 1
        if self._first < 0:
            self._first = i
        self._last = i

    def _raised(self, i: int, char: str, size: float) -> bool:
        """Whether a power starts here. Without a mark, ten to the 23rd would read as 1023."""
        if not (char.isdigit() or char in "-−+") or size > 0.9 * self.size() or not _POWER_OF.search("".join(self._chars[-5:])):
            return False
        return _baseline(self._text, i) - _baseline(self._text, self._last) > 0.2 * self.size()


# A number, a bracket, or something as short as a unit. A small number behind a longer word is a footnote mark.
_POWER_OF = re.compile(r"(?:[\d)]|(?<![^\W\d_])[^\W\d_]{1,3})$")


def _baseline(text: pdfium.PdfTextPage, index: int) -> float:
    x, y = ctypes.c_double(), ctypes.c_double()
    pdfium_c.FPDFText_GetCharOrigin(text, index, x, y)
    return y.value


def _glyph_size(text: pdfium.PdfTextPage, index: int) -> float:
    # The font size alone ignores scaling in the text matrix, which many PDF writers use to set the size.
    size = pdfium_c.FPDFText_GetFontSize(text, index)
    matrix = pdfium_c.FS_MATRIX()
    if pdfium_c.FPDFText_GetMatrix(text, index, ctypes.byref(matrix)):
        size *= (matrix.c**2 + matrix.d**2) ** 0.5
    return round(size, 1)


def _place(tables: list[Table], text: pdfium.PdfTextPage, index: int) -> tuple[Table, tuple[int, int]] | tuple[None, None]:
    if tables:
        left, bottom, right, top = text.get_charbox(index, loose=True)
        for table in tables:
            if cell := table.cell((left + right) / 2, (bottom + top) / 2):
                return table, cell
    return None, None


def _holds_a_table(table: Table, text: pdfium.PdfTextPage, count: int) -> bool:
    """Boxes around a formula or a chart's grid are drawn like a table, but don't have text side by side in several rows."""
    filled: dict[int, set[int]] = {}
    for i in range(count):
        if pdfium_c.FPDFText_GetUnicode(text, i) > 32:
            _, cell = _place([table], text, i)
            if cell:
                filled.setdefault(cell[0], set()).add(cell[1])
                if sum(len(columns) > 1 for columns in filled.values()) > 1:
                    return True
    return False


def _table_lines(table: Table, cells: dict[tuple[int, int], _Run], page: int) -> list[Line]:
    rows = []
    for row in sorted({r for r, _ in cells}):
        runs = [cells.get((row, column)) for column in range(len(table.columns) - 1)]
        filled = [r for r in runs if r]
        rows.append(Line("", filled[0].size(), page, bold=sum(r.bold() for r in filled) > len(filled) / 2, cells=[r.value() if r else "" for r in runs]))
    return _rows(rows)


# A cell that opens with a number, unless that is a year.
_VALUE = re.compile(r"[^\w\s]?\s*(?!(?:19|20)\d\d\b)\d")


def _rows(rows: list[Line]) -> list[Line]:
    """Marks the row that names the columns, if there is one, and drops columns that are empty throughout."""
    used = [i for i in range(len(rows[0].cells)) if any(r.cells[i] for r in rows)]
    for row in rows:
        row.cells = [row.cells[i] for i in used]
        row.text = CELL.join(c for c in row.cells if c)
    first, rest = rows[0], rows[1:]
    named = sum(bool(c) for c in first.cells) > 1
    stands_out = first.bold and not all(r.bold for r in rest)
    # Many files don't say what is bold. The corner cell is often left empty.
    plain_names = len(used) > 2 and all(first.cells[1:]) and not any(_VALUE.match(c) for c in first.cells)
    first.names_columns = bool(rest) and named and (stands_out or plain_names)
    return [r for r in rows if r.text]


def _is_bold(text: pdfium.PdfTextPage, index: int) -> bool:
    if pdfium_c.FPDFText_GetFontWeight(text, index) >= 600:
        return True
    # Many PDFs only say so in the font's name.
    name = ctypes.create_string_buffer(128)
    pdfium_c.FPDFText_GetFontInfo(text, index, name, len(name), None)
    return b"bold" in name.value.lower()


def _docx_lines(source: Path) -> list[Line]:
    try:
        with zipfile.ZipFile(source) as archive:
            parts = archive.infolist()
            text = sum(i.file_size for i in parts if i.filename.endswith((".xml", ".rels")))
            if text > MAX_UNPACKED_TEXT_BYTES or sum(i.file_size for i in parts) > MAX_UNPACKED_BYTES:
                raise UploadProblem("This Word document is too large once unpacked.")
        document = docx.Document(str(source))
        lines = []
        for item in document.iter_inner_content():
            if isinstance(item, docx.table.Table):
                lines += _docx_rows(item)
                continue
            text = clean(item.text)
            if not text:
                continue
            style = (item.style.name if item.style else "") or ""
            heading = re.match(r"Heading (\d)", style)
            depth = int(heading[1]) if heading else 1 if style == "Title" else None
            lines.append(Line(text, BODY_SIZE, 1, depth))
        return lines
    except UploadProblem:
        raise
    except Exception as error:  # python-docx raises many kinds for damaged files
        raise UploadProblem("This Word document could not be opened. It may be damaged.") from error


def _docx_rows(table: docx.table.Table) -> list[Line]:
    width = len(table.columns)
    rows = []
    for row in table.rows:
        cells, seen = [], None
        for cell in row.cells:
            # A cell that spans columns is listed once for each of them.
            cells.append("" if cell._tc is seen else clean(cell.text))
            seen = cell._tc
        cells = (cells + [""] * width)[:max(width, len(cells))]
        if any(cells):
            runs = [r for c in row.cells for p in c.paragraphs for r in p.runs if r.text.strip()]
            rows.append(Line("", BODY_SIZE, 1, bold=bool(runs) and all(r.bold for r in runs), cells=cells))
    if len(rows) > 1 and len({len(r.cells) for r in rows}) == 1:
        return _rows(rows)
    return [Line(", ".join(c for c in r.cells if c) + ".", BODY_SIZE, 1) for r in rows]


def _text_lines(text: str) -> list[Line]:
    lines = []
    for raw in text.replace("\x00", "").splitlines():
        value = clean(raw)
        if not value:
            # Kept as an empty line so the viewer shows paragraphs.
            lines.append(Line("", BODY_SIZE, 1))
            continue
        heading = re.match(r"(#{1,4})\s+(.+)", value)
        lines.append(Line(heading[2] if heading else value, BODY_SIZE, 1, len(heading[1]) if heading else None))
    return lines


def _paginate(lines: list[Line]) -> Extracted:
    """Gives formats without pages some, breaking only between lines."""
    pages: list[list[Line]] = [[]]
    size = 0
    for line in lines:
        if size and size + len(line.text) > TEXT_PAGE_CHARS:
            pages.append([])
            size = 0
        line.page = len(pages)
        pages[-1].append(line)
        size += len(line.text) + 1
    text_pages = ["\n".join(f"\n{x.text}" if x.heading_depth else x.text for x in page).strip() for page in pages]
    return Extracted([x for x in lines if x.text], len(pages), text_pages)


def clean(text: str) -> str:
    """One space between words, no control characters, and ligatures such as 'ﬁ' spelled out."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c if c.isprintable() else " " for c in text)
    return re.sub(r"\s+", " ", text).strip()
