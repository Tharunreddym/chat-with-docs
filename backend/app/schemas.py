from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DocumentOut(BaseModel):
    id: str
    filename: str
    kind: Literal["pdf", "docx", "txt", "md"]
    status: Literal["processing", "ready", "failed"]
    error: str | None
    page_count: int
    chunk_count: int
    size_bytes: int
    uploaded_at: datetime


class DocumentListOut(BaseModel):
    documents: list[DocumentOut]
    total: int


class PageOut(BaseModel):
    number: int
    text: str
    highlight: tuple[int, int] | None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=20_000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=200)
    document_ids: list[str] | None = Field(None, max_length=500)  # None searches everything


class SourceOut(BaseModel):
    """A numbered passage. The answer refers to it as [number]."""

    number: int
    chunk_id: int
    document_id: str
    filename: str
    kind: str
    page: int
    text: str


class HealthOut(BaseModel):
    status: str
    version: str
    model: str | None
    embeddings: str | None
