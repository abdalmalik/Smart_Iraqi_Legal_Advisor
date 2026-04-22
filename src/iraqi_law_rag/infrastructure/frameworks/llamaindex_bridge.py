from __future__ import annotations

from iraqi_law_rag.domain.exceptions import OptionalDependencyMissingError
from iraqi_law_rag.domain.models import LegalChunk, LegalDocument


class LlamaIndexLegalIngestionAdapter:
    def available(self) -> bool:
        try:
            import llama_index  # type: ignore  # noqa: F401
        except ImportError:
            return False
        return True

    def to_documents(self, documents: list[LegalDocument]) -> list:
        try:
            from llama_index.core import Document  # type: ignore
        except ImportError as exc:  # pragma: no cover - optional dependency path
            raise OptionalDependencyMissingError(
                "LlamaIndex adapter requested but `llama_index` is not installed."
            ) from exc

        return [
            Document(
                text=document.text,
                doc_id=document.document_id,
                metadata={
                    "source_id": document.source_id,
                    "title": document.title,
                    "category": document.category,
                    "issuing_authority": document.issuing_authority,
                    "jurisdiction": document.jurisdiction,
                    "publication_date": document.publication_date,
                    "source_url": document.source_url,
                    "version_id": document.version_id,
                    "trust_level": document.trust_level,
                },
            )
            for document in documents
        ]

    def to_nodes(self, chunks: list[LegalChunk]) -> list:
        try:
            from llama_index.core.schema import TextNode  # type: ignore
        except ImportError as exc:  # pragma: no cover - optional dependency path
            raise OptionalDependencyMissingError(
                "LlamaIndex adapter requested but `llama_index` is not installed."
            ) from exc

        return [
            TextNode(
                text=chunk.text,
                id_=chunk.chunk_id,
                metadata={
                    "document_id": chunk.document_id,
                    "title": chunk.title,
                    "article_number": chunk.article_number,
                    "clause_label": chunk.clause_label,
                    "hierarchy_level": chunk.hierarchy_level,
                    **chunk.metadata,
                },
            )
            for chunk in chunks
        ]

