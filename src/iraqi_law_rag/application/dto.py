from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from iraqi_law_rag.domain.models import GroundedAnswer, RetrievalFilters, RetrievalHit


@dataclass(slots=True)
class QueryRequest:
    question: str
    conversation_id: str = "default"
    consultation_title: str | None = None
    filters: RetrievalFilters = field(default_factory=RetrievalFilters)


@dataclass(slots=True)
class QueryResult:
    answer: GroundedAnswer
    retrieved_chunks: list[RetrievalHit]
    ui_hints: dict[str, Any]
    consultation_id: str
    user_message_id: str
    assistant_message_id: str
