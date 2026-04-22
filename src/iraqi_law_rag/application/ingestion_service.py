from __future__ import annotations

from iraqi_law_rag.domain.models import IngestionReport, LegalDocument, VectorRecord
from iraqi_law_rag.domain.protocols import Chunker, DocumentRepository, EmbeddingProvider, VectorIndex
from iraqi_law_rag.infrastructure.frameworks.llamaindex_bridge import LlamaIndexLegalIngestionAdapter
from iraqi_law_rag.observability import MetricsRegistry


class IngestionService:
    def __init__(
        self,
        repository: DocumentRepository,
        chunker: Chunker,
        embedding_provider: EmbeddingProvider,
        vector_index: VectorIndex,
        metrics: MetricsRegistry,
        llamaindex_adapter: LlamaIndexLegalIngestionAdapter | None = None,
    ) -> None:
        self.repository = repository
        self.chunker = chunker
        self.embedding_provider = embedding_provider
        self.vector_index = vector_index
        self.metrics = metrics
        self.llamaindex_adapter = llamaindex_adapter

    def ingest_documents(self, documents: list[LegalDocument]) -> IngestionReport:
        job = self.repository.create_ingestion_job(len(documents))
        ingested_documents = 0
        skipped_duplicates = 0
        created_chunks = 0
        framework_notes: dict[str, object] = {"llamaindex_nodes": 0}
        status = "completed"

        try:
            for document in documents:
                duplicate = self.repository.find_document_by_checksum(document.checksum)
                if duplicate and duplicate.source_id == document.source_id:
                    skipped_duplicates += 1
                    continue

                chunks = self.chunker.chunk_document(document)
                document.article_count = sum(
                    1 for chunk in chunks if chunk.hierarchy_level == "article"
                ) or len(chunks)
                document.summary = document.summary or self._build_summary(document.text)
                document.metadata = {
                    **document.metadata,
                    "article_count": document.article_count,
                    "summary": document.summary,
                }
                self.repository.upsert_document(document)
                self.repository.replace_chunks(document.document_id, chunks)
                records = [
                    VectorRecord(
                        item_id=chunk.chunk_id,
                        values=self.embedding_provider.embed(chunk.normalized_text),
                        metadata={"document_id": chunk.document_id, **chunk.metadata},
                    )
                    for chunk in chunks
                ]
                self.vector_index.upsert(records)
                ingested_documents += 1
                created_chunks += len(chunks)

                if self.llamaindex_adapter and self.llamaindex_adapter.available():
                    nodes = self.llamaindex_adapter.to_nodes(chunks)
                    framework_notes["llamaindex_nodes"] = (
                        framework_notes.get("llamaindex_nodes", 0) + len(nodes)
                    )
        except Exception as exc:
            status = "failed"
            framework_notes["error"] = str(exc)
            raise
        finally:
            self.repository.update_ingestion_job(
                job_id=job.job_id,
                processed_documents=ingested_documents,
                skipped_duplicates=skipped_duplicates,
                created_chunks=created_chunks,
                status=status,
                notes=framework_notes,
            )

        self.metrics.inc("documents_ingested_total", ingested_documents)
        self.metrics.inc("chunks_created_total", created_chunks)
        self.metrics.set_gauge("vector_index_size", self.vector_index.size())
        return IngestionReport(
            ingested_documents=ingested_documents,
            skipped_duplicates=skipped_duplicates,
            created_chunks=created_chunks,
            framework_notes=framework_notes,
            job_id=job.job_id,
        )

    def _build_summary(self, text: str) -> str:
        compact = " ".join(text.split())
        if len(compact) <= 220:
            return compact
        return f"{compact[:220].rstrip()}..."
