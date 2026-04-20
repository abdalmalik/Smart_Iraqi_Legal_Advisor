from __future__ import annotations

import json
from pathlib import Path

from iraqi_law_rag.domain.models import LegalDocument, SourceTrust
from iraqi_law_rag.domain.protocols import TextNormalizer


class JsonlLegalDocumentLoader:
    def __init__(self, normalizer: TextNormalizer) -> None:
        self.normalizer = normalizer

    def load(self, path: str | Path) -> list[LegalDocument]:
        documents: list[LegalDocument] = []
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            payload = json.loads(line)
            documents.append(self.from_payload(payload))
        return documents

    def from_payload(self, payload: dict) -> LegalDocument:
        source_id = payload["source_id"]
        version_id = payload.get("version_id") or "current"
        document_id = payload.get("document_id") or f"{source_id}:{version_id}"
        text = payload["text"].strip()
        summary = payload.get("summary")
        if not summary:
            compact = " ".join(text.split())
            summary = compact if len(compact) <= 220 else f"{compact[:220].rstrip()}..."
        return LegalDocument(
            document_id=document_id,
            source_id=source_id,
            title=payload["title"].strip(),
            category=payload.get("category", "other"),
            issuing_authority=payload.get("issuing_authority", "غير محدد"),
            jurisdiction=payload.get("jurisdiction", "IQ"),
            publication_date=payload.get("publication_date"),
            source_url=payload.get("source_url"),
            version_id=payload.get("version_id"),
            trust_level=payload.get("trust_level", SourceTrust.OFFICIAL.value),
            language=payload.get("language", "ar"),
            text=text,
            checksum=self.normalizer.checksum(text),
            metadata=payload.get("metadata", {}),
            summary=summary,
            article_count=int(payload.get("article_count") or 0),
            status=payload.get("status", "active"),
        )
