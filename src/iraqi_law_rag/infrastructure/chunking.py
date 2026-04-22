from __future__ import annotations

import re

from iraqi_law_rag.domain.models import HierarchyLevel, LegalChunk, LegalDocument
from iraqi_law_rag.domain.protocols import TextNormalizer


ARTICLE_PATTERN = re.compile(
    r"(?im)^\s*(المادة)\s*[\(\-–]?\s*([0-9٠-٩]+(?:\s*مكرر)?)\s*[\)\-–]?\s*[:\-]?"
)
CLAUSE_PATTERN = re.compile(
    r"(?im)^\s*(اولاً|أولاً|اولا|ثانياً|ثانيا|ثالثاً|ثالثا|رابعاً|رابعا|خامساً|خامسا|سادساً|سادسا|سابعاً|سابعا|ثامناً|ثامنا|تاسعاً|تاسعا|عاشراً|عاشرا|[0-9٠-٩]+\s*[\-\.)])\s*[:\-]?"
)


class LegalArticleChunker:
    def __init__(self, normalizer: TextNormalizer) -> None:
        self.normalizer = normalizer

    def chunk_document(self, document: LegalDocument) -> list[LegalChunk]:
        matches = list(ARTICLE_PATTERN.finditer(document.text))
        if not matches:
            return self._ensure_unique_chunk_ids(self._fallback_chunks(document))

        chunks: list[LegalChunk] = []
        for index, match in enumerate(matches):
            start = match.start()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(document.text)
            article_text = document.text[start:end].strip()
            article_number = self.normalizer.canonicalize_article_number(match.group(2))
            article_chunk = self._build_chunk(
                document=document,
                text=article_text,
                article_number=article_number,
                clause_label=None,
                hierarchy_level=HierarchyLevel.ARTICLE.value,
            )
            chunks.append(article_chunk)
            chunks.extend(self._build_clause_chunks(document, article_text, article_number))
        return self._ensure_unique_chunk_ids(chunks)

    def _build_clause_chunks(
        self,
        document: LegalDocument,
        article_text: str,
        article_number: str,
    ) -> list[LegalChunk]:
        matches = list(CLAUSE_PATTERN.finditer(article_text))
        if not matches:
            return []

        clause_chunks: list[LegalChunk] = []
        for index, match in enumerate(matches):
            start = match.start()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(article_text)
            clause_text = article_text[start:end].strip()
            clause_label = match.group(1).strip()
            clause_chunks.append(
                self._build_chunk(
                    document=document,
                    text=clause_text,
                    article_number=article_number,
                    clause_label=clause_label,
                    hierarchy_level=HierarchyLevel.CLAUSE.value,
                )
            )
        return clause_chunks

    def _fallback_chunks(self, document: LegalDocument) -> list[LegalChunk]:
        paragraphs = [part.strip() for part in document.text.split("\n\n") if part.strip()]
        chunks: list[LegalChunk] = []
        for index, paragraph in enumerate(paragraphs, start=1):
            chunks.append(
                self._build_chunk(
                    document=document,
                    text=paragraph,
                    article_number=None,
                    clause_label=f"فقرة {index}",
                    hierarchy_level=HierarchyLevel.CLAUSE.value,
                )
            )
        return chunks

    def _build_chunk(
        self,
        document: LegalDocument,
        text: str,
        article_number: str | None,
        clause_label: str | None,
        hierarchy_level: str,
    ) -> LegalChunk:
        normalized_text = self.normalizer.normalize_search(text)
        tokens = self.normalizer.tokenize(text)
        chunk_suffix = hierarchy_level
        if article_number:
            chunk_suffix = f"{article_number}:{hierarchy_level}"
        if clause_label:
            chunk_suffix = f"{chunk_suffix}:{self.normalizer.normalize_search(clause_label)}"
        citation_label = document.title
        if article_number:
            citation_label = f"{citation_label} - المادة {article_number}"
        if clause_label:
            citation_label = f"{citation_label} - {clause_label}"
        return LegalChunk(
            chunk_id=f"{document.document_id}:{chunk_suffix}",
            document_id=document.document_id,
            title=document.title,
            article_number=article_number,
            clause_label=clause_label,
            hierarchy_level=hierarchy_level,
            citation_label=citation_label,
            text=text,
            normalized_text=normalized_text,
            tokens=tokens,
            checksum=self.normalizer.checksum(text),
            metadata={
                "source_id": document.source_id,
                "category": document.category,
                "issuing_authority": document.issuing_authority,
                "jurisdiction": document.jurisdiction,
                "publication_date": document.publication_date,
                "source_url": document.source_url,
                "version_id": document.version_id,
                "trust_level": document.trust_level,
                "language": document.language,
            },
        )

    def _ensure_unique_chunk_ids(self, chunks: list[LegalChunk]) -> list[LegalChunk]:
        seen: dict[str, int] = {}
        for chunk in chunks:
            base_chunk_id = chunk.chunk_id
            rank = seen.get(base_chunk_id, 0) + 1
            seen[base_chunk_id] = rank
            if rank == 1:
                continue
            chunk.chunk_id = f"{base_chunk_id}:dup-{rank}"
            chunk.metadata = {**chunk.metadata, "duplicate_rank": rank}
        return chunks
