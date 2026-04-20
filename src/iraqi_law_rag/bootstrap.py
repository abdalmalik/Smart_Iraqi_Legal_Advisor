from __future__ import annotations

from dataclasses import dataclass

from iraqi_law_rag.application.ingestion_service import IngestionService
from iraqi_law_rag.application.query_service import LegalQueryService
from iraqi_law_rag.config import AppSettings
from iraqi_law_rag.infrastructure.chunking import LegalArticleChunker
from iraqi_law_rag.infrastructure.embeddings.hash_embedding import HashEmbeddingProvider
from iraqi_law_rag.infrastructure.frameworks.haystack_bridge import HaystackPipelineFactory
from iraqi_law_rag.infrastructure.frameworks.llamaindex_bridge import LlamaIndexLegalIngestionAdapter
from iraqi_law_rag.infrastructure.generation.grounded import GroundedAnswerGenerator
from iraqi_law_rag.infrastructure.indexing.faiss_index import FaissVectorIndex
from iraqi_law_rag.infrastructure.indexing.in_memory_index import InMemoryVectorIndex
from iraqi_law_rag.infrastructure.loaders import JsonlLegalDocumentLoader
from iraqi_law_rag.infrastructure.normalization import ArabicLegalNormalizer
from iraqi_law_rag.infrastructure.repositories.sqlite_store import SQLiteLegalRepository
from iraqi_law_rag.infrastructure.retrieval.hybrid import HybridLegalRetriever
from iraqi_law_rag.infrastructure.retrieval.query_parser import LegalQueryParser
from iraqi_law_rag.observability import MetricsRegistry, configure_logging


@dataclass(slots=True)
class ApplicationContainer:
    settings: AppSettings
    repository: SQLiteLegalRepository
    loader: JsonlLegalDocumentLoader
    ingestion_service: IngestionService
    query_service: LegalQueryService
    metrics: MetricsRegistry
    haystack_pipeline: object | None = None


def create_container(settings: AppSettings | None = None) -> ApplicationContainer:
    resolved_settings = settings or AppSettings.from_env()
    resolved_settings.ensure_directories()
    configure_logging(resolved_settings.log_level)

    metrics = MetricsRegistry()
    normalizer = ArabicLegalNormalizer()
    repository = SQLiteLegalRepository(
        database_path=resolved_settings.database_path,
        schema_path=resolved_settings.project_root / "sql" / "schema.sql",
    )
    loader = JsonlLegalDocumentLoader(normalizer)
    chunker = LegalArticleChunker(normalizer)
    embedding_provider = HashEmbeddingProvider(normalizer, resolved_settings.embedding_dim)
    vector_index = _build_vector_index(resolved_settings)
    query_parser = LegalQueryParser(normalizer)
    retriever = HybridLegalRetriever(repository, vector_index, embedding_provider)
    answer_generator = GroundedAnswerGenerator(resolved_settings)
    llamaindex_adapter = (
        LlamaIndexLegalIngestionAdapter() if resolved_settings.use_llamaindex else None
    )
    ingestion_service = IngestionService(
        repository=repository,
        chunker=chunker,
        embedding_provider=embedding_provider,
        vector_index=vector_index,
        metrics=metrics,
        llamaindex_adapter=llamaindex_adapter,
    )
    query_service = LegalQueryService(
        repository=repository,
        query_parser=query_parser,
        retriever=retriever,
        answer_generator=answer_generator,
        embedding_provider=embedding_provider,
        vector_index=vector_index,
        metrics=metrics,
    )
    query_service.rebuild_index()
    haystack_pipeline = None
    if resolved_settings.use_haystack:
        factory = HaystackPipelineFactory()
        if factory.available():
            try:
                haystack_pipeline = factory.build_query_pipeline(
                    query_parser,
                    retriever,
                    answer_generator,
                )
            except Exception:
                haystack_pipeline = None

    return ApplicationContainer(
        settings=resolved_settings,
        repository=repository,
        loader=loader,
        ingestion_service=ingestion_service,
        query_service=query_service,
        metrics=metrics,
        haystack_pipeline=haystack_pipeline,
    )


def _build_vector_index(settings: AppSettings):
    backend = settings.vector_backend.lower()
    if backend in {"faiss", "auto"}:
        try:
            return FaissVectorIndex(
                dimension=settings.embedding_dim,
                index_path=settings.vector_index_path,
                metadata_path=settings.vector_metadata_path,
            )
        except Exception:
            if backend == "faiss":
                raise
    return InMemoryVectorIndex()
