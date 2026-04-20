from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class LegalCategory(str, Enum):
    CONSTITUTION = "constitution"
    STATUTE = "statute"
    REGULATION = "regulation"
    JUDGMENT = "judgment"
    COMMENTARY = "commentary"
    OTHER = "other"


class SourceTrust(str, Enum):
    OFFICIAL = "official"
    TRUSTED_SECONDARY = "trusted-secondary"
    COMMUNITY = "community"


class HierarchyLevel(str, Enum):
    DOCUMENT = "document"
    ARTICLE = "article"
    CLAUSE = "clause"


@dataclass(slots=True)
class LegalDocument:
    document_id: str
    source_id: str
    title: str
    category: str
    issuing_authority: str
    jurisdiction: str
    publication_date: str | None
    source_url: str | None
    version_id: str | None
    trust_level: str
    language: str
    text: str
    checksum: str
    metadata: dict[str, Any] = field(default_factory=dict)
    summary: str | None = None
    article_count: int = 0
    status: str = "active"
    created_at: str | None = None
    updated_at: str | None = None
    last_indexed_at: str | None = None


@dataclass(slots=True)
class LegalChunk:
    chunk_id: str
    document_id: str
    title: str
    article_number: str | None
    clause_label: str | None
    hierarchy_level: str
    citation_label: str
    text: str
    normalized_text: str
    tokens: list[str]
    checksum: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class RetrievalFilters:
    category: str | None = None
    issuing_authority: str | None = None
    document_id: str | None = None


@dataclass(slots=True)
class ParsedLegalQuery:
    original_text: str
    normalized_text: str
    tokens: list[str]
    detected_article_number: str | None
    explicit_title: str | None
    filters: RetrievalFilters = field(default_factory=RetrievalFilters)
    detected_law_family: str | None = None
    question_type: str = "general"
    focus_terms: list[str] = field(default_factory=list)
    asks_for_binary_ruling: bool = False


@dataclass(slots=True)
class RetrievalHit:
    chunk: LegalChunk
    score: float
    strategy: str
    reasons: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Evidence:
    chunk_id: str
    citation_label: str
    quote: str
    score: float
    source_url: str | None = None


@dataclass(slots=True)
class GroundedAnswer:
    answer_text: str
    assistant_explanation: str
    evidences: list[Evidence]
    insufficient_evidence: bool
    confidence_label: str
    confidence_score: float
    warnings: list[str] = field(default_factory=list)
    direct_answer: str = ""
    authority_level: str = "غير محدد"
    answer_mode: str = "analysis"
    disclaimer: str = (
        "هذا المحتوى لأغراض المعلومات والبحث القانوني ولا يُعد استشارة قانونية مهنية أو تمثيلاً قانونياً."
    )


@dataclass(slots=True)
class VectorRecord:
    item_id: str
    values: list[float]
    metadata: dict[str, Any]


@dataclass(slots=True)
class IngestionReport:
    ingested_documents: int
    skipped_duplicates: int
    created_chunks: int
    framework_notes: dict[str, Any] = field(default_factory=dict)
    job_id: str | None = None


@dataclass(slots=True)
class Consultation:
    consultation_id: str
    title: str
    status: str
    created_at: str
    updated_at: str
    message_count: int = 0


@dataclass(slots=True)
class ConsultationMessage:
    message_id: str
    consultation_id: str
    role: str
    content: str
    created_at: str
    citations: list[dict[str, Any]] = field(default_factory=list)
    confidence_label: str | None = None
    confidence_score: float | None = None


@dataclass(slots=True)
class DashboardOverview:
    total_documents: int
    total_consultations: int
    total_messages: int
    categories_count: int
    indexed_chunks: int
    total_ingestion_jobs: int


@dataclass(slots=True)
class CategoryStat:
    category: str
    count: int


@dataclass(slots=True)
class DocumentSearchResult:
    document_id: str
    title: str
    category: str
    summary: str
    issuing_authority: str
    publication_date: str | None
    source_url: str | None
    article_count: int
    score: float


@dataclass(slots=True)
class IngestionJob:
    job_id: str
    submitted_documents: int
    processed_documents: int
    skipped_duplicates: int
    created_chunks: int
    status: str
    notes: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    completed_at: str | None = None
