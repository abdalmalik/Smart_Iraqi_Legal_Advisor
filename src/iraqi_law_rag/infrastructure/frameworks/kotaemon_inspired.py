from __future__ import annotations

from iraqi_law_rag.domain.models import GroundedAnswer, RetrievalHit


def build_ui_hints(answer: GroundedAnswer, hits: list[RetrievalHit]) -> dict:
    return {
        "low_retrieval_warning": answer.insufficient_evidence or answer.confidence_score < 0.55,
        "default_evidence_panel_open": True,
        "focus_chunk_id": hits[0].chunk.chunk_id if hits else None,
        "citation_preview": [
            {
                "chunk_id": hit.chunk.chunk_id,
                "citation_label": hit.chunk.citation_label,
                "score": round(hit.score, 4),
            }
            for hit in hits[:3]
        ],
    }

