from __future__ import annotations

from iraqi_law_rag.domain.models import ParsedLegalQuery, RetrievalHit
from iraqi_law_rag.domain.protocols import DocumentRepository, EmbeddingProvider, Retriever, VectorIndex


QUESTION_TYPE_TERMS: dict[str, list[str]] = {
    "article_lookup": ["الماده", "نص", "حكم"],
    "penalty": ["عقوبه", "جزاء", "يعاقب", "سجن", "غرامه", "اعدام"],
    "classification": ["تكييف", "وصف", "مسؤوليه", "شروع", "جريمه"],
    "procedure": ["دعوي", "طعن", "استئناف", "تمييز", "تبليغ", "اجراء"],
    "deadline": ["ميعاد", "مده", "مهله", "تقادم"],
    "jurisdiction": ["اختصاص", "محكمه", "جهه"],
    "evidence": ["اثبات", "دليل", "بينه", "شاهد"],
    "definition": ["تعريف", "معني", "يقصد"],
}

LAW_FAMILY_CATEGORIES = {
    "constitutional": "constitution",
    "criminal": "statute",
    "criminal-procedure": "statute",
    "civil-procedure": "statute",
    "civil": "statute",
    "personal-status": "statute",
    "labor": "statute",
}


class HybridLegalRetriever(Retriever):
    def __init__(
        self,
        repository: DocumentRepository,
        vector_index: VectorIndex,
        embedding_provider: EmbeddingProvider,
    ) -> None:
        self.repository = repository
        self.vector_index = vector_index
        self.embedding_provider = embedding_provider

    def retrieve(self, parsed_query: ParsedLegalQuery, top_k: int) -> list[RetrievalHit]:
        chunks = self.repository.list_chunks(parsed_query.filters)
        aggregate: dict[str, RetrievalHit] = {}

        for chunk, score, reason in self._exact_candidates(parsed_query, chunks):
            self._merge_hit(
                aggregate,
                RetrievalHit(
                    chunk=chunk,
                    score=score,
                    strategy="exact",
                    reasons=[reason],
                ),
            )

        for chunk, score, reason in self._law_family_candidates(parsed_query, chunks):
            self._merge_hit(
                aggregate,
                RetrievalHit(
                    chunk=chunk,
                    score=score,
                    strategy="law_family",
                    reasons=[reason],
                ),
            )

        for chunk, score, reason in self._question_type_candidates(parsed_query, chunks):
            self._merge_hit(
                aggregate,
                RetrievalHit(
                    chunk=chunk,
                    score=score,
                    strategy="question_type",
                    reasons=[reason],
                ),
            )

        lexical_scores = self._lexical_scores(parsed_query, chunks)
        for chunk, score, reason in lexical_scores[: top_k * 3]:
            self._merge_hit(
                aggregate,
                RetrievalHit(
                    chunk=chunk,
                    score=score,
                    strategy="lexical",
                    reasons=[reason],
                ),
            )

        query_vector = self.embedding_provider.embed(parsed_query.normalized_text)
        vector_hits = self.vector_index.search(query_vector, top_k=top_k * 3, filters=parsed_query.filters)
        chunk_by_id = {chunk.chunk_id: chunk for chunk in chunks}
        for item_id, score, _metadata in vector_hits:
            chunk = chunk_by_id.get(item_id)
            if chunk is None:
                continue
            self._merge_hit(
                aggregate,
                RetrievalHit(
                    chunk=chunk,
                    score=max(0.0, score) * 0.48,
                    strategy="dense",
                    reasons=["dense_similarity"],
                ),
            )

        reranked = self._rerank(list(aggregate.values()), parsed_query)
        return reranked[:top_k]

    def _exact_candidates(self, parsed_query: ParsedLegalQuery, chunks: list) -> list[tuple]:
        candidates = []
        if parsed_query.detected_article_number:
            for chunk in chunks:
                if chunk.article_number == parsed_query.detected_article_number:
                    score = 1.15 if chunk.hierarchy_level == "article" else 0.92
                    candidates.append((chunk, score, "exact_article_match"))

        if parsed_query.explicit_title:
            for chunk in chunks:
                if parsed_query.explicit_title in chunk.title:
                    score = 0.34 if chunk.hierarchy_level == "article" else 0.22
                    candidates.append((chunk, score, "exact_title_match"))
        return candidates

    def _law_family_candidates(self, parsed_query: ParsedLegalQuery, chunks: list) -> list[tuple]:
        if not parsed_query.detected_law_family:
            return []

        preferred_category = LAW_FAMILY_CATEGORIES.get(parsed_query.detected_law_family)
        candidates = []
        for chunk in chunks:
            score = 0.0
            reasons: list[str] = []
            if parsed_query.explicit_title and parsed_query.explicit_title in chunk.title:
                score += 0.18
                reasons.append("law_family_title_match")
            if preferred_category and chunk.metadata.get("category") == preferred_category:
                score += 0.08
                reasons.append("law_family_category_match")
            if score > 0:
                candidates.append((chunk, score, "+".join(reasons)))
        return candidates

    def _question_type_candidates(self, parsed_query: ParsedLegalQuery, chunks: list) -> list[tuple]:
        if parsed_query.question_type == "general":
            return self._topic_candidates(parsed_query, chunks)

        terms = QUESTION_TYPE_TERMS.get(parsed_query.question_type, [])
        candidates = []
        for chunk in chunks:
            normalized = chunk.normalized_text
            overlap = sum(1 for term in terms if term in normalized)
            if overlap == 0:
                continue
            score = min(0.28, overlap * 0.08)
            reason = f"question_type_{parsed_query.question_type}_match"
            if parsed_query.question_type == "article_lookup" and chunk.hierarchy_level == "article":
                score += 0.06
            candidates.append((chunk, score, reason))

        candidates.extend(self._topic_candidates(parsed_query, chunks))
        return candidates

    def _topic_candidates(self, parsed_query: ParsedLegalQuery, chunks: list) -> list[tuple]:
        candidates = []
        if parsed_query.detected_law_family != "criminal":
            return candidates

        normalized = parsed_query.normalized_text
        homicide_terms = ["قتل", "رصاص", "اطلق", "جثه", "فارق الحياه", "ميت"]
        if not any(term in normalized for term in homicide_terms):
            return candidates

        preferred_articles = {"29", "30", "31", "405", "406"}
        for chunk in chunks:
            if "قانون العقوبات العراقي" not in chunk.title:
                continue
            if chunk.article_number not in preferred_articles:
                continue

            score = 0.16
            reason = "criminal_topic_match"
            if chunk.article_number in {"30", "31"}:
                score = 0.31
                reason = "attempt_or_impossible_crime_boost"
            elif chunk.article_number in {"405", "406"}:
                score = 0.29
                reason = "intentional_homicide_boost"
            candidates.append((chunk, score, reason))
        return candidates

    def _lexical_scores(self, parsed_query: ParsedLegalQuery, chunks: list) -> list[tuple]:
        query_terms = parsed_query.focus_terms or parsed_query.tokens
        if not query_terms:
            return []

        unique_query = set(query_terms)
        scores = []
        for chunk in chunks:
            overlap = unique_query.intersection(chunk.tokens)
            if not overlap:
                continue

            title_overlap = sum(1 for term in unique_query if term and term in chunk.title)
            coverage = len(overlap) / max(len(unique_query), 1)
            title_bonus = min(0.12, title_overlap * 0.03)
            score = coverage * 0.75 + title_bonus
            reason = "focus_term_overlap" if parsed_query.focus_terms else "token_overlap"
            scores.append((chunk, score, reason))

        scores.sort(key=lambda item: item[1], reverse=True)
        return scores

    def _rerank(self, hits: list[RetrievalHit], parsed_query: ParsedLegalQuery) -> list[RetrievalHit]:
        for hit in hits:
            if parsed_query.detected_article_number and hit.chunk.article_number == parsed_query.detected_article_number:
                hit.score += 0.45
                hit.reasons.append("rerank_article_boost")

            if parsed_query.explicit_title and parsed_query.explicit_title in hit.chunk.title:
                hit.score += 0.18
                hit.reasons.append("rerank_title_match")

            focus_bonus = self._focus_term_bonus(hit, parsed_query)
            if focus_bonus:
                hit.score += focus_bonus
                hit.reasons.append("rerank_focus_coverage")

            question_bonus = self._question_type_bonus(hit, parsed_query)
            if question_bonus:
                hit.score += question_bonus
                hit.reasons.append(f"rerank_{parsed_query.question_type}_boost")

            trust_bonus = self._trust_bonus(hit)
            if trust_bonus:
                hit.score += trust_bonus
                hit.reasons.append("rerank_source_trust_boost")

            if hit.chunk.hierarchy_level == "article" and parsed_query.question_type in {"article_lookup", "classification"}:
                hit.score += 0.05
                hit.reasons.append("rerank_article_granularity")

        hits.sort(key=lambda item: item.score, reverse=True)
        return hits

    def _focus_term_bonus(self, hit: RetrievalHit, parsed_query: ParsedLegalQuery) -> float:
        focus_terms = parsed_query.focus_terms or parsed_query.tokens
        if not focus_terms:
            return 0.0
        overlap = sum(1 for term in focus_terms if term in hit.chunk.normalized_text)
        return min(0.22, overlap * 0.035)

    def _question_type_bonus(self, hit: RetrievalHit, parsed_query: ParsedLegalQuery) -> float:
        normalized = hit.chunk.normalized_text
        question_type = parsed_query.question_type

        if question_type == "article_lookup":
            return 0.10 if hit.chunk.hierarchy_level == "article" else 0.03
        if question_type == "penalty" and any(term in normalized for term in ["يعاقب", "عقوبه", "سجن", "غرامه", "اعدام"]):
            return 0.12
        if question_type == "procedure" and any(
            term in normalized for term in ["دعوي", "اختصاص", "طعن", "استئناف", "تمييز", "تبليغ"]
        ):
            return 0.12
        if question_type == "deadline" and any(term in normalized for term in ["مده", "ميعاد", "تقادم", "خلال"]):
            return 0.12
        if question_type == "jurisdiction" and any(term in normalized for term in ["اختصاص", "محكمه", "جهه قضائيه"]):
            return 0.12
        if question_type == "evidence" and any(term in normalized for term in ["اثبات", "دليل", "بينه", "شاهد"]):
            return 0.12
        if question_type == "classification" and any(term in normalized for term in ["شروع", "جريمه", "قتل", "مسؤوليه"]):
            return 0.10
        return 0.0

    def _trust_bonus(self, hit: RetrievalHit) -> float:
        trust_level = (hit.chunk.metadata.get("trust_level") or "").lower()
        return {
            "official": 0.14,
            "trusted-secondary": 0.07,
            "community": 0.02,
        }.get(trust_level, 0.0)

    def _merge_hit(self, aggregate: dict[str, RetrievalHit], incoming: RetrievalHit) -> None:
        existing = aggregate.get(incoming.chunk.chunk_id)
        if existing is None:
            aggregate[incoming.chunk.chunk_id] = incoming
            return

        existing.score += incoming.score
        existing.reasons.extend(reason for reason in incoming.reasons if reason not in existing.reasons)
        if incoming.strategy not in existing.strategy:
            existing.strategy = f"{existing.strategy}+{incoming.strategy}"
