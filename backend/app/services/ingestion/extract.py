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

FILE_TYPES = {".pdf": "pdf", ".docx": "docx", ".txt": "txt", ".md": "md"}
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain", "md": "text/markdown",
}
BODY_SIZE = 10.0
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
                lines += _pdf_lines(text, i + 1)
                text.close()
                page.close()
            return Extracted(lines, total)
        finally:
            pdf.close()


def _pdf_lines(text: pdfium.PdfTextPage, page: int) -> list[Line]:
    lines: list[Line] = []
    chars: list[str] = []
    sizes: dict[float, int] = {}
    drawn: list[int] = []

    def flush():
        value = clean("".join(chars))
        if value:
            # A label at the start of a sentence is often bold too, so both ends of the line have to be.
            bold = bool(drawn) and _is_bold(text, drawn[0]) and _is_bold(text, drawn[-1])
            lines.append(Line(value, max(sizes, key=lambda s: sizes[s]) if sizes else 0.0, page, bold=bold))
        chars.clear()
        sizes.clear()
        drawn.clear()

    matrix = pdfium_c.FS_MATRIX()
    for i in range(text.count_chars()):
        code = pdfium_c.FPDFText_GetUnicode(text, i)
        if code in (10, 13):
            flush()
            continue
        # PDFium marks a hyphen at a line end with U+0002 or U+FFFE.
        char = "-" if code in (2, 0xFFFE) else chr(code) if code else ""
        chars.append(char)
        if char.strip():
            drawn.append(i)
            # The font size alone ignores scaling in the text matrix, which many PDF writers use to set the size.
            size = pdfium_c.FPDFText_GetFontSize(text, i)
            if pdfium_c.FPDFText_GetMatrix(text, i, ctypes.byref(matrix)):
                size *= (matrix.c**2 + matrix.d**2) ** 0.5
            size = round(size, 1)
            sizes[size] = sizes.get(size, 0) + 1
    flush()
    return lines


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
                for row in item.rows:
                    cells = list(dict.fromkeys(clean(c.text) for c in row.cells))
                    if any(cells):
                        lines.append(Line(", ".join(c for c in cells if c) + ".", BODY_SIZE, 1))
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
