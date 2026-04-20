from __future__ import annotations

from typing import Protocol

from iraqi_law_rag.domain.models import (
    CategoryStat,
    Consultation,
    ConsultationMessage,
    DashboardOverview,
    DocumentSearchResult,
    GroundedAnswer,
    IngestionJob,
    LegalChunk,
    LegalDocument,
    ParsedLegalQuery,
    RetrievalFilters,
    RetrievalHit,
    VectorRecord,
)


class TextNormalizer(Protocol):
    def normalize_search(self, text: str) -> str: ...

    def tokenize(self, text: str) -> list[str]: ...

    def checksum(self, text: str) -> str: ...

    def canonicalize_article_number(self, value: str) -> str: ...


class Chunker(Protocol):
    def chunk_document(self, document: LegalDocument) -> list[LegalChunk]: ...


class EmbeddingProvider(Protocol):
    def embed(self, text: str) -> list[float]: ...


class VectorIndex(Protocol):
    def upsert(self, records: list[VectorRecord]) -> None: ...

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filters: RetrievalFilters | None = None,
    ) -> list[tuple[str, float, dict]]: ...

    def reset(self) -> None: ...

    def size(self) -> int: ...


class DocumentRepository(Protocol):
    def upsert_document(self, document: LegalDocument) -> None: ...

    def find_document_by_checksum(self, checksum: str) -> LegalDocument | None: ...

    def replace_chunks(self, document_id: str, chunks: list[LegalChunk]) -> None: ...

    def list_chunks(self, filters: RetrievalFilters | None = None) -> list[LegalChunk]: ...

    def list_documents(
        self,
        category: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[LegalDocument]: ...

    def get_document(self, document_id: str) -> LegalDocument | None: ...

    def delete_document(self, document_id: str) -> bool: ...

    def search_documents(
        self,
        query: str,
        category: str | None = None,
        limit: int = 20,
    ) -> list[DocumentSearchResult]: ...

    def ensure_consultation(
        self,
        consultation_id: str,
        title: str | None = None,
    ) -> Consultation: ...

    def create_consultation(self, title: str | None = None) -> Consultation: ...

    def get_consultation(self, consultation_id: str) -> Consultation | None: ...

    def list_consultations(self, limit: int = 20, offset: int = 0) -> list[Consultation]: ...

    def list_recent_consultations(self, limit: int = 5) -> list[Consultation]: ...

    def delete_consultation(self, consultation_id: str) -> bool: ...

    def save_message(
        self,
        consultation_id: str,
        role: str,
        content: str,
        citations: list[dict[str, object]] | None = None,
        confidence_label: str | None = None,
        confidence_score: float | None = None,
    ) -> ConsultationMessage: ...

    def list_messages(self, consultation_id: str) -> list[ConsultationMessage]: ...

    def save_turn(self, conversation_id: str, question: str, answer_text: str) -> None: ...

    def get_dashboard_overview(self) -> DashboardOverview: ...

    def list_category_stats(self) -> list[CategoryStat]: ...

    def create_ingestion_job(self, submitted_documents: int) -> IngestionJob: ...

    def update_ingestion_job(
        self,
        job_id: str,
        processed_documents: int,
        skipped_duplicates: int,
        created_chunks: int,
        status: str,
        notes: dict[str, object] | None = None,
    ) -> None: ...

    def list_ingestion_jobs(self, limit: int = 10) -> list[IngestionJob]: ...


class Retriever(Protocol):
    def retrieve(self, parsed_query: ParsedLegalQuery, top_k: int) -> list[RetrievalHit]: ...


class AnswerGenerator(Protocol):
    def generate(
        self,
        question: str,
        parsed_query: ParsedLegalQuery,
        hits: list[RetrievalHit],
    ) -> GroundedAnswer: ...
