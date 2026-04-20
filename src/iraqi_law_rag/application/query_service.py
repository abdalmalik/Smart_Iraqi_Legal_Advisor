from __future__ import annotations

from dataclasses import asdict

from iraqi_law_rag.application.dto import QueryRequest, QueryResult
from iraqi_law_rag.domain.models import VectorRecord
from iraqi_law_rag.domain.protocols import (
    AnswerGenerator,
    DocumentRepository,
    EmbeddingProvider,
    Retriever,
    VectorIndex,
)
from iraqi_law_rag.infrastructure.frameworks.kotaemon_inspired import build_ui_hints
from iraqi_law_rag.infrastructure.retrieval.query_parser import LegalQueryParser
from iraqi_law_rag.observability import MetricsRegistry


class LegalQueryService:
    def __init__(
        self,
        repository: DocumentRepository,
        query_parser: LegalQueryParser,
        retriever: Retriever,
        answer_generator: AnswerGenerator,
        embedding_provider: EmbeddingProvider,
        vector_index: VectorIndex,
        metrics: MetricsRegistry,
    ) -> None:
        self.repository = repository
        self.query_parser = query_parser
        self.retriever = retriever
        self.answer_generator = answer_generator
        self.embedding_provider = embedding_provider
        self.vector_index = vector_index
        self.metrics = metrics

    def ask(self, request: QueryRequest) -> QueryResult:
        consultation = self.repository.ensure_consultation(
            request.conversation_id,
            title=request.consultation_title or self._build_consultation_title(request.question),
        )
        user_message = self.repository.save_message(
            consultation_id=consultation.consultation_id,
            role="user",
            content=request.question,
        )
        parsed_query = self.query_parser.parse(request.question, request.filters)
        hits = self.retriever.retrieve(parsed_query, top_k=6)
        answer = self.answer_generator.generate(request.question, parsed_query, hits)
        assistant_message = self.repository.save_message(
            consultation_id=consultation.consultation_id,
            role="assistant",
            content=answer.answer_text,
            citations=[asdict(evidence) for evidence in answer.evidences],
            confidence_label=answer.confidence_label,
            confidence_score=answer.confidence_score,
        )
        self.metrics.inc("chat_queries_total", 1)
        self.metrics.set_gauge("last_query_hit_count", float(len(hits)))
        return QueryResult(
            answer=answer,
            retrieved_chunks=hits,
            ui_hints=build_ui_hints(answer, hits),
            consultation_id=consultation.consultation_id,
            user_message_id=user_message.message_id,
            assistant_message_id=assistant_message.message_id,
        )

    def rebuild_index(self) -> int:
        chunks = self.repository.list_chunks()
        records = [
            VectorRecord(
                item_id=chunk.chunk_id,
                values=self.embedding_provider.embed(chunk.normalized_text),
                metadata={"document_id": chunk.document_id, **chunk.metadata},
            )
            for chunk in chunks
        ]
        self.vector_index.reset()
        if records:
            self.vector_index.upsert(records)
        self.metrics.set_gauge("vector_index_size", self.vector_index.size())
        return len(records)

    def _build_consultation_title(self, question: str) -> str:
        compact = " ".join(question.split())
        if not compact:
            return "استشارة قانونية جديدة"
        return compact if len(compact) <= 72 else f"{compact[:72].rstrip()}..."
