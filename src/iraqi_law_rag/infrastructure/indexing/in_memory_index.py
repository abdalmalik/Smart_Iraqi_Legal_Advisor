from __future__ import annotations

import math

from iraqi_law_rag.domain.models import RetrievalFilters, VectorRecord


class InMemoryVectorIndex:
    def __init__(self) -> None:
        self._vectors: dict[str, list[float]] = {}
        self._metadata: dict[str, dict] = {}

    def upsert(self, records: list[VectorRecord]) -> None:
        for record in records:
            self._vectors[record.item_id] = record.values
            self._metadata[record.item_id] = record.metadata

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filters: RetrievalFilters | None = None,
    ) -> list[tuple[str, float, dict]]:
        results: list[tuple[str, float, dict]] = []
        for item_id, vector in self._vectors.items():
            metadata = self._metadata[item_id]
            if filters and not self._matches_filters(metadata, filters):
                continue
            score = self._cosine(query_vector, vector)
            results.append((item_id, score, metadata))
        results.sort(key=lambda item: item[1], reverse=True)
        return results[:top_k]

    def reset(self) -> None:
        self._vectors.clear()
        self._metadata.clear()

    def size(self) -> int:
        return len(self._vectors)

    def _matches_filters(self, metadata: dict, filters: RetrievalFilters) -> bool:
        if filters.category and metadata.get("category") != filters.category:
            return False
        if filters.issuing_authority and metadata.get("issuing_authority") != filters.issuing_authority:
            return False
        if filters.document_id and metadata.get("document_id") != filters.document_id:
            return False
        return True

    def _cosine(self, left: list[float], right: list[float]) -> float:
        numerator = sum(a * b for a, b in zip(left, right))
        left_norm = math.sqrt(sum(value * value for value in left)) or 1.0
        right_norm = math.sqrt(sum(value * value for value in right)) or 1.0
        return numerator / (left_norm * right_norm)

