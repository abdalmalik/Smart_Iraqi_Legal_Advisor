from __future__ import annotations

import hashlib
import re


_DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u0640]")
_PUNCTUATION_RE = re.compile(r"[^\w\s]")
_WHITESPACE_RE = re.compile(r"\s+")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_LETTER_MAP = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ؤ": "و",
        "ئ": "ي",
        "ى": "ي",
        "ة": "ه",
    }
)


class ArabicLegalNormalizer:
    def normalize_search(self, text: str) -> str:
        value = text.translate(_ARABIC_DIGITS).translate(_LETTER_MAP)
        value = _DIACRITICS_RE.sub("", value)
        value = _PUNCTUATION_RE.sub(" ", value)
        value = _WHITESPACE_RE.sub(" ", value).strip().lower()
        return value

    def tokenize(self, text: str) -> list[str]:
        normalized = self.normalize_search(text)
        return [token for token in normalized.split(" ") if token]

    def checksum(self, text: str) -> str:
        normalized = self.normalize_search(text)
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    def canonicalize_article_number(self, value: str) -> str:
        cleaned = self.normalize_search(value)
        return cleaned.replace(" ", "")

