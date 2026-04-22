from __future__ import annotations

import unittest

from iraqi_law_rag.infrastructure.normalization import ArabicLegalNormalizer


class ArabicLegalNormalizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.normalizer = ArabicLegalNormalizer()

    def test_normalize_arabic_letters_and_digits(self) -> None:
        value = self.normalizer.normalize_search("المادة ١٤: الإخلالُ بالمساواةِ")
        self.assertEqual(value, "الماده 14 الاخلال بالمساواه")


if __name__ == "__main__":
    unittest.main()

