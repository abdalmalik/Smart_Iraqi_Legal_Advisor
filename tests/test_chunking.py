from __future__ import annotations

import unittest

from iraqi_law_rag.domain.models import LegalDocument
from iraqi_law_rag.infrastructure.chunking import LegalArticleChunker
from iraqi_law_rag.infrastructure.normalization import ArabicLegalNormalizer


class LegalChunkerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.normalizer = ArabicLegalNormalizer()
        self.chunker = LegalArticleChunker(self.normalizer)

    def test_extracts_article_chunks(self) -> None:
        document = LegalDocument(
            document_id="doc-1",
            source_id="doc-1",
            title="دستور تجريبي",
            category="constitution",
            issuing_authority="جهة اختبار",
            jurisdiction="IQ",
            publication_date=None,
            source_url=None,
            version_id=None,
            trust_level="official",
            language="ar",
            text="المادة (13): نص أول.\n\nالمادة (14): نص ثان.",
            checksum=self.normalizer.checksum("المادة (13): نص أول.\n\nالمادة (14): نص ثان."),
        )
        chunks = self.chunker.chunk_document(document)
        article_chunks = [chunk for chunk in chunks if chunk.hierarchy_level == "article"]
        self.assertEqual(len(article_chunks), 2)
        self.assertEqual(article_chunks[0].article_number, "13")
        self.assertEqual(article_chunks[1].article_number, "14")

    def test_deduplicates_repeated_clause_chunk_ids(self) -> None:
        text = (
            "المادة (40):\n"
            "1- فقرة اولى.\n"
            "2- فقرة ثانية.\n"
            "1- فقرة اولى مكررة.\n"
            "2- فقرة ثانية مكررة."
        )
        document = LegalDocument(
            document_id="doc-2",
            source_id="doc-2",
            title="قانون تجريبي",
            category="statute",
            issuing_authority="جهة اختبار",
            jurisdiction="IQ",
            publication_date=None,
            source_url=None,
            version_id=None,
            trust_level="official",
            language="ar",
            text=text,
            checksum=self.normalizer.checksum(text),
        )

        chunks = self.chunker.chunk_document(document)
        chunk_ids = [chunk.chunk_id for chunk in chunks]

        self.assertEqual(len(chunk_ids), len(set(chunk_ids)))
        self.assertTrue(any(":dup-" in chunk_id for chunk_id in chunk_ids))


if __name__ == "__main__":
    unittest.main()
