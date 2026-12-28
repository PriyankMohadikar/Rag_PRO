"""Splits a document at its headings. Mirrors frontend/src/lib/engine/chunk.ts, which can't see bold type or tables."""

import re
from dataclasses import dataclass, replace

from .extract import Line

MAX_WORDS = 130
MIN_WORDS = 6
# A longer bold line is emphasis, not a heading.
MAX_BOLD_HEADING_WORDS = 12
_NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+\S")
# Opens a passage cut from a table and names its columns.
COLUMNS = "Columns: "
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[^\W_a-z]|[\"'“‘])")


@dataclass
class Chunk:
    page: int
    heading_path: list[str]
    content: str


def sentences(text: str) -> list[str]:
    """The parts that can be quoted: sentences, and the rows of a table without the line that names its columns."""
    parts = [x for x in text.split("\n") if not x.startswith(COLUMNS)] if _is_table(text) else _SENTENCE_END.split(text)
    return [s.strip() for s in parts if s.strip()]


def _is_table(text: str) -> bool:
    # Only rows are kept on lines of their own.
    return "\n" in text


def columns(text: str) -> str:
    """The line that names a table's columns, or nothing."""
    line = text.split("\n", 1)[0]
    return line if line.startswith(COLUMNS) else ""


def join(parts: list[str], text: str) -> str:
    """Puts neighbouring sentences or rows back together as they are in the passage they come from."""
    return ("\n" if _is_table(text) else " ").join(parts)


def chunk(document_name: str, lines: list[Line]) -> list[Chunk]:
    body = _body_size(lines)
    # In a document set in bold throughout, bold says nothing.
    bold_means_heading = sum(len(x.text) for x in lines if x.bold) < 0.3 * sum(len(x.text) for x in lines)
    chunks: list[Chunk] = []
    path: list[tuple[int, str]] = []
    buffer: list[str] = []
    page = 1
    furniture = _furniture(lines, body)
    rows: list[Line] = []
    names: Line | None = None
    # Size of the heading we are still inside, so a title that wraps stays one heading.
    open_heading: float | None = None

    def headings() -> list[str]:
        return [title for _, title in path] or [document_name]

    def flush():
        text = _join(buffer)
        buffer.clear()
        if len(text.split()) < MIN_WORDS:
            return
        part: list[str] = []
        words = 0
        for sentence in sentences(text):
            count = len(sentence.split())
            if part and words + count > MAX_WORDS:
                chunks.append(Chunk(page, headings(), " ".join(part)))
                part, words = [], 0
            part.append(sentence)
            words += count
        if part:
            chunks.append(Chunk(page, headings(), " ".join(part)))

    def flush_rows():
        nonlocal names
        if rows and rows[0].names_columns:
            names = rows.pop(0)
        elif names and rows and (names.page != rows[0].page - 1 or len(names.cells) != len(rows[0].cells)):
            names = None
        head = [COLUMNS + names.text] if names else []
        part: list[str] = []
        for row in rows:
            if part and sum(len(x.split()) for x in [*head, *part, row.text]) > MAX_WORDS:
                chunks.append(Chunk(rows[0].page, headings(), "\n".join([*head, *part])))
                part = []
            part.append(row.text)
        if part:
            chunks.append(Chunk(rows[0].page, headings(), "\n".join([*head, *part])))
        if names and rows:
            names = replace(names, page=rows[0].page)
        rows.clear()

    for i, line in enumerate(lines):
        if i in furniture:
            continue
        if line.cells:
            if rows and (line.names_columns or line.page != rows[0].page):
                flush_rows()
            if not rows:
                flush()
            rows.append(line)
            open_heading = None
            continue
        if rows:
            flush_rows()
        names = None  # Text in between, so the next table is another one.
        if line.page != page:
            flush()
            page = line.page
        numbered = _NUMBERED.match(line.text)
        looks_like_heading = len(line.text) < 90 and line.text[-1] not in ".,;:"
        bold = (bold_means_heading and line.bold and line.size >= body and line.text[0].isalnum()
                and len(line.text.split()) <= MAX_BOLD_HEADING_WORDS and any(c.isalpha() for c in line.text))
        is_heading = line.heading_depth is not None or (
            looks_like_heading and (line.size > body * 1.12 or bold or (numbered is not None and line.size != body and line.size >= body * 0.9)))
        if is_heading:
            if path and open_heading == line.size and line.heading_depth is None and not numbered:
                depth, title = path[-1]
                path[-1] = (depth, f"{title} {line.text}")
                continue
            flush()
            open_heading = line.size
            depth = line.heading_depth or (numbered[1].count(".") + 1 if numbered else 1 if line.size > body * 1.12 else 2)
            path = [h for h in path if h[0] < depth] + [(depth, line.text)]
        else:
            buffer.append(line.text)
            open_heading = None
    flush_rows()
    flush()
    return chunks


def _furniture(lines: list[Line], body: float) -> set[int]:
    """Running heads and page numbers: small text that comes back on other pages with at most its numbers changed."""
    small = {i: re.sub(r"\d+", "#", x.text) for i, x in enumerate(lines) if not x.cells and x.size < body * 0.9}
    pages: dict[str, set[int]] = {}
    for i, text in small.items():
        pages.setdefault(text, set()).add(lines[i].page)
    return {i for i, text in small.items() if len(pages[text]) > 1 or not any(c.isalpha() for c in text)}


def _join(lines: list[str]) -> str:
    text = ""
    for line in lines:
        # A word broken across lines is put back together.
        if text.endswith("-") and len(text) > 1 and text[-2].isalpha() and line[:1].islower():
            text = text[:-1] + line
        else:
            text = f"{text} {line}" if text else line
    return text


def _body_size(lines: list[Line]) -> float:
    weight: dict[float, int] = {}
    for line in lines:
        weight[line.size] = weight.get(line.size, 0) + len(line.text)
    return max(weight, key=lambda s: weight[s]) if weight else 0.0
