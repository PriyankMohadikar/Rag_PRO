"""Splits a document at its headings. Mirrors frontend/src/lib/engine/chunk.ts, which can't see bold type."""

import re
from dataclasses import dataclass

from .extract import Line

MAX_WORDS = 130
MIN_WORDS = 6
# A longer bold line is emphasis, not a heading.
MAX_BOLD_HEADING_WORDS = 12
_NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+\S")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[^\W_a-z]|[\"'“‘])")


@dataclass
class Chunk:
    page: int
    heading_path: list[str]
    content: str


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


def chunk(document_name: str, lines: list[Line]) -> list[Chunk]:
    body = _body_size(lines)
    # In a document set in bold throughout, bold says nothing.
    bold_means_heading = sum(len(x.text) for x in lines if x.bold) < 0.3 * sum(len(x.text) for x in lines)
    chunks: list[Chunk] = []
    path: list[tuple[int, str]] = []
    buffer: list[str] = []
    page = 1
    # Size of the heading we are still inside, so a title that wraps stays one heading.
    open_heading: float | None = None

    def flush():
        text = _join(buffer)
        buffer.clear()
        if len(text.split()) < MIN_WORDS:
            return
        headings = [title for _, title in path] or [document_name]
        part: list[str] = []
        words = 0
        for sentence in sentences(text):
            count = len(sentence.split())
            if part and words + count > MAX_WORDS:
                chunks.append(Chunk(page, headings, " ".join(part)))
                part, words = [], 0
            part.append(sentence)
            words += count
        if part:
            chunks.append(Chunk(page, headings, " ".join(part)))

    for line in lines:
        if line.page != page:
            flush()
            page = line.page
        numbered = _NUMBERED.match(line.text)
        looks_like_heading = len(line.text) < 90 and line.text[-1] not in ".,;:"
        bold = (bold_means_heading and line.bold and line.size >= body and line.text[0].isalnum()
                and len(line.text.split()) <= MAX_BOLD_HEADING_WORDS and any(c.isalpha() for c in line.text))
        is_heading = line.heading_depth is not None or (
            looks_like_heading and (line.size > body * 1.12 or bold or (numbered is not None and line.size != body)))
        if is_heading:
            if path and open_heading == line.size and line.heading_depth is None and not numbered:
                depth, title = path[-1]
                path[-1] = (depth, f"{title} {line.text}")
                continue
            flush()
            open_heading = line.size
            depth = line.heading_depth or (numbered[1].count(".") + 1 if numbered else 1 if line.size > body * 1.12 else 2)
            path = [h for h in path if h[0] < depth] + [(depth, line.text)]
        elif line.size >= body * 0.9:
            # Smaller text is page furniture: running heads, page numbers, footnote marks.
            buffer.append(line.text)
            open_heading = None
    flush()
    return chunks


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
