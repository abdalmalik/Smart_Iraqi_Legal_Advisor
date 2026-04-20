from __future__ import annotations

from pydantic import BaseModel, Field


class QueryFiltersModel(BaseModel):
    category: str | None = None
    issuing_authority: str | None = None
    document_id: str | None = None


class ChatQueryRequestModel(BaseModel):
    question: str = Field(min_length=3)
    conversation_id: str = "default"
    consultation_title: str | None = None
    filters: QueryFiltersModel | None = None


class SendConsultationMessageRequestModel(BaseModel):
    question: str = Field(min_length=3)


class CreateConsultationRequestModel(BaseModel):
    title: str | None = Field(default=None, min_length=3)


class IngestDocumentModel(BaseModel):
    source_id: str
    title: str
    text: str
    category: str = "other"
    issuing_authority: str = "غير محدد"
    jurisdiction: str = "IQ"
    publication_date: str | None = None
    source_url: str | None = None
    version_id: str | None = None
    trust_level: str = "official"
    language: str = "ar"
    summary: str | None = None
    article_count: int | None = None
    status: str = "active"
    metadata: dict = Field(default_factory=dict)


class IngestDocumentsRequestModel(BaseModel):
    documents: list[IngestDocumentModel]


class CreateDocumentRequestModel(IngestDocumentModel):
    pass
