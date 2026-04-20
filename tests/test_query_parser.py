from __future__ import annotations

import unittest

from iraqi_law_rag.infrastructure.normalization import ArabicLegalNormalizer
from iraqi_law_rag.infrastructure.retrieval.query_parser import LegalQueryParser


class LegalQueryParserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.parser = LegalQueryParser(ArabicLegalNormalizer())

    def test_parser_detects_article_lookup_and_constitution(self) -> None:
        parsed = self.parser.parse("ما الذي تقرره المادة 14 من الدستور العراقي؟")
        self.assertEqual(parsed.detected_article_number, "14")
        self.assertEqual(parsed.question_type, "article_lookup")
        self.assertEqual(parsed.detected_law_family, "constitutional")
        self.assertEqual(parsed.explicit_title, "دستور جمهورية العراق")
        self.assertIn("14", parsed.focus_terms)

    def test_parser_detects_procedural_binary_question(self) -> None:
        parsed = self.parser.parse("هل يجوز الطعن تمييزاً بعد فوات الميعاد؟")
        self.assertEqual(parsed.question_type, "deadline")
        self.assertTrue(parsed.asks_for_binary_ruling)
        self.assertIn("ميعاد", parsed.focus_terms)

    def test_parser_detects_criminal_classification_signals(self) -> None:
        parsed = self.parser.parse("ما التكييف القانوني لإطلاق النار بقصد القتل على جثة؟")
        self.assertEqual(parsed.detected_law_family, "criminal")
        self.assertEqual(parsed.question_type, "classification")
        self.assertIn("شروع", parsed.tokens)
        self.assertIn("تكييف", parsed.focus_terms)


if __name__ == "__main__":
    unittest.main()
