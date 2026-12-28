"""The wire format. Mirrors frontend/src/lib/api/types.ts; docs/API_CONTRACT.md explains it."""

from typing import ClassVar, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_serializer
from pydantic.alias_generators import to_camel

StageId = Literal["rewrite", "cache", "search", "rerank", "answer"]


class Wire(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, serialize_by_alias=True)
    # TypeScript optional fields: left out when empty, where the others are sent as null.
    optional: ClassVar[tuple[str, ...]] = ()

    @model_serializer(mode="wrap")
    def _leave_out_empty(self, handler):
        data = handler(self)
        return {k: v for k, v in data.items() if v is not None or k not in self.optional}


class LibraryDocument(Wire):
    id: UUID
    name: str
    file_type: Literal["pdf", "docx", "txt", "md"]
    origin: Literal["library", "yours"]
    size_bytes: int
    pages: int
    pages_read: int
    status: Literal["queued", "reading", "ready", "failed"]
    error: str | None = None
    optional = ("error",)


class PublicConfig(Wire):
    max_upload_mb: int
    max_pages: int
    max_documents: int
    answer_model: str
    runs_locally: bool


class TextSource(Wire):
    pages: list[str]


class Passage(Wire):
    id: UUID
    document_id: UUID
    page: int
    heading_path: list[str]
    text: str


class Citation(Wire):
    n: int
    passage_id: UUID
    document_id: UUID
    page: int
    heading_path: list[str]
    quote: str


class AnswerSegment(Wire):
    text: str
    citation: int | None


class Candidate(Wire):
    passage: Passage
    keyword_rank: int | None
    similarity_rank: int | None
    fused_rank: int
    rerank_rank: int
    rerank_score: float
    citation: int | None = None


class CacheDecision(Wire):
    outcome: Literal["exact", "similar", "rejected", "miss", "skipped"]
    nearest_question: str | None = None
    similarity: float | None = None
    threshold: float
    optional = ("nearestQuestion", "similarity")


class StageTime(Wire):
    id: StageId
    ms: float


class Trace(Wire):
    engine: Literal["server"] = "server"
    question: str
    standalone_question: str
    rewritten: bool
    cache: CacheDecision
    candidates: list[Candidate]
    passages_searched: int
    stages: list[StageTime]
    llm_calls: int
    tokens: int


class Answer(Wire):
    id: UUID
    kind: Literal["answer", "not-found", "clarify"]
    segments: list[AnswerSegment]
    citations: list[Citation]
    trace: Trace


class AskRequest(Wire):
    question: str = Field(min_length=1, max_length=500)
    history: list[str] = Field(default_factory=list, max_length=50)
    skip_cache: bool = False


class StageEvent(Wire):
    type: Literal["stage"] = "stage"
    stage: StageId


class SegmentEvent(Wire):
    type: Literal["segment"] = "segment"
    index: int
    text: str
    citation: Citation | None


class DoneEvent(Wire):
    type: Literal["done"] = "done"
    answer: Answer


class ErrorEvent(Wire):
    type: Literal["error"] = "error"
    detail: str


AnswerEvent = StageEvent | SegmentEvent | DoneEvent | ErrorEvent
