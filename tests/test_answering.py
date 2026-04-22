from __future__ import annotations

import unittest
from pathlib import Path

from iraqi_law_rag.config import AppSettings
from iraqi_law_rag.domain.models import ParsedLegalQuery, RetrievalHit, RetrievalFilters
from iraqi_law_rag.infrastructure.chunking import LegalArticleChunker
from iraqi_law_rag.infrastructure.generation.grounded import GroundedAnswerGenerator
from iraqi_law_rag.infrastructure.loaders import JsonlLegalDocumentLoader
from iraqi_law_rag.infrastructure.normalization import ArabicLegalNormalizer


class AnsweringTests(unittest.TestCase):
    def setUp(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        self.settings = AppSettings(
            env="test",
            name="test",
            name_ar="اختبار",
            host="127.0.0.1",
            port=8080,
            log_level="INFO",
            default_language="ar",
            data_dir=project_root / "storage",
            database_path=project_root / "storage" / "answer-test.db",
            vector_backend="memory",
            vector_index_path=project_root / "storage" / "answer.index",
            vector_metadata_path=project_root / "storage" / "answer.json",
            embedding_dim=128,
            top_k=6,
            min_evidence_score=0.42,
            use_haystack=False,
            use_llamaindex=False,
            require_official_sources=False,
            enable_sample_data=False,
            public_base_url="http://localhost:8080",
            project_root=project_root,
        )
        normalizer = ArabicLegalNormalizer()
        loader = JsonlLegalDocumentLoader(normalizer)
        document = loader.from_payload(
            {
                "source_id": "mini-doc",
                "title": "نص تجريبي",
                "category": "constitution",
                "issuing_authority": "اختبار",
                "text": "المادة (14): العراقيون متساوون أمام القانون.",
            }
        )
        self.chunk = LegalArticleChunker(normalizer).chunk_document(document)[0]
        self.generator = GroundedAnswerGenerator(self.settings)

    def test_generator_refuses_when_no_hits(self) -> None:
        answer = self.generator.generate(
            "سؤال غير مدعوم",
            ParsedLegalQuery(
                original_text="سؤال غير مدعوم",
                normalized_text="سؤال غير مدعوم",
                tokens=["سؤال"],
                detected_article_number=None,
                explicit_title=None,
                filters=RetrievalFilters(),
            ),
            [],
        )
        self.assertTrue(answer.insufficient_evidence)
        self.assertIn("الخلاصة المباشرة", answer.answer_text)
        self.assertIn("الوقائع المعروضة", answer.answer_text)
        self.assertIn("النتيجة", answer.answer_text)
        self.assertIn("غير كاف", answer.answer_text)
        self.assertEqual(answer.answer_mode, "insufficient")
        self.assertEqual(answer.authority_level, "غير كاف")

    def test_generator_returns_structured_grounded_answer_when_hits_exist(self) -> None:
        answer = self.generator.generate(
            "ما الذي تقرره المادة 14؟",
            ParsedLegalQuery(
                original_text="ما الذي تقرره المادة 14؟",
                normalized_text="ما الذي تقرره المادة 14",
                tokens=["الماده", "14"],
                detected_article_number="14",
                explicit_title=None,
                filters=RetrievalFilters(),
                question_type="article_lookup",
                focus_terms=["الماده", "14", "حكم"],
            ),
            [RetrievalHit(chunk=self.chunk, score=0.91, strategy="article_lookup")],
        )
        self.assertFalse(answer.insufficient_evidence)
        self.assertIn("الخلاصة المباشرة", answer.answer_text)
        self.assertIn("الوقائع المعروضة", answer.answer_text)
        self.assertIn("الأساس القانوني المسترجع", answer.answer_text)
        self.assertIn("التحليل القانوني", answer.answer_text)
        self.assertIn("النتيجة", answer.answer_text)
        self.assertIn("المادة 14", answer.answer_text)
        self.assertIn("وفق", answer.direct_answer)
        self.assertTrue(answer.authority_level)

    def test_generator_classifies_impossible_homicide_when_supporting_articles_exist(self) -> None:
        normalizer = ArabicLegalNormalizer()
        loader = JsonlLegalDocumentLoader(normalizer)
        penal_doc = loader.from_payload(
            {
                "source_id": "penal-demo",
                "title": "قانون العقوبات العراقي",
                "category": "statute",
                "issuing_authority": "الجمهورية العراقية",
                "text": (
                    "المادة (30): ويعتبر شروعاً في ارتكاب الجريمة كل فعل صدر بقصد ارتكاب جناية "
                    "أو جنحة مستحيلة التنفيذ.\n\n"
                    "المادة (405): من قتل نفساً عمداً يعاقب بالسجن المؤبد أو المؤقت."
                ),
            }
        )
        chunks = LegalArticleChunker(normalizer).chunk_document(penal_doc)
        answer = self.generator.generate(
            "إذا أطلق شخص النار بقصد القتل فأصاب جثة، فما التكييف القانوني؟",
            ParsedLegalQuery(
                original_text="إذا أطلق شخص النار بقصد القتل فأصاب جثة، فما التكييف القانوني؟",
                normalized_text="اذا اطلق شخص النار بقصد القتل فاصاب جثه فما التكييف القانوني",
                tokens=["اطلق", "شخص", "النار", "قتل", "جثه"],
                detected_article_number=None,
                explicit_title=None,
                filters=RetrievalFilters(),
                detected_law_family="criminal",
                question_type="classification",
                focus_terms=["قتل", "شروع", "جثه", "تكييف"],
            ),
            [
                RetrievalHit(chunk=chunks[0], score=0.94, strategy="dense"),
                RetrievalHit(chunk=chunks[1], score=0.83, strategy="dense"),
            ],
        )
        self.assertIn("الخلاصة المباشرة", answer.answer_text)
        self.assertIn("التحليل القانوني", answer.answer_text)
        self.assertIn("شروع في قتل عمد", answer.answer_text)
        self.assertIn("مستحيلة التنفيذ", answer.answer_text)
        self.assertIn("الجواب الأقرب قانوناً", answer.direct_answer)


    def test_generator_prefers_explicit_law_title_match_over_unrelated_official_hit(self) -> None:
        normalizer = ArabicLegalNormalizer()
        loader = JsonlLegalDocumentLoader(normalizer)
        labor_doc = loader.from_payload(
            {
                "source_id": "labor-demo",
                "title": "قانون العمل العراقي رقم 37 لسنة 2015",
                "category": "statute",
                "issuing_authority": "مجلس النواب العراقي",
                "trust_level": "trusted-secondary",
                "text": "المادة (1): ينظم هذا القانون علاقات العمل وشروط الاستخدام وحماية الحقوق العمالية.",
            }
        )
        official_doc = loader.from_payload(
            {
                "source_id": "penal-demo",
                "title": "قانون العقوبات رقم 111 لسنة 1969",
                "category": "statute",
                "issuing_authority": "جمهورية العراق",
                "trust_level": "official",
                "text": "المادة (97): يبين هذا النص حكماً جزائياً لا يتعلق بقانون العمل.",
            }
        )
        labor_chunk = LegalArticleChunker(normalizer).chunk_document(labor_doc)[0]
        official_chunk = LegalArticleChunker(normalizer).chunk_document(official_doc)[0]

        answer = self.generator.generate(
            "ما الذي ينظمه قانون العمل العراقي رقم 37 لسنة 2015؟",
            ParsedLegalQuery(
                original_text="ما الذي ينظمه قانون العمل العراقي رقم 37 لسنة 2015؟",
                normalized_text="ما الذي ينظمه قانون العمل العراقي رقم 37 لسنة 2015",
                tokens=["قانون", "العمل", "العراقي", "37", "2015"],
                detected_article_number=None,
                explicit_title="قانون العمل العراقي",
                filters=RetrievalFilters(),
                detected_law_family="labor",
                question_type="general",
                focus_terms=["قانون العمل", "العمل", "37", "2015"],
            ),
            [
                RetrievalHit(chunk=labor_chunk, score=0.88, strategy="exact"),
                RetrievalHit(chunk=official_chunk, score=0.81, strategy="lexical"),
            ],
        )

        self.assertTrue(answer.evidences)
        self.assertIn("قانون العمل العراقي", answer.evidences[0].citation_label)
        self.assertIn("قانون العمل العراقي", answer.direct_answer)


if __name__ == "__main__":
    unittest.main()
