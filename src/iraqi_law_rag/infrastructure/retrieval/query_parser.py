from __future__ import annotations

import re

from iraqi_law_rag.domain.models import ParsedLegalQuery, RetrievalFilters
from iraqi_law_rag.domain.protocols import TextNormalizer


ARTICLE_REFERENCE_RE = re.compile(r"(?:الماده|المادة)\s*[\(\-–]?\s*([0-9٠-٩]+(?:\s*مكرر)?)")

LAW_FAMILY_RULES: dict[str, dict[str, str | list[str]]] = {
    "constitutional": {
        "title": "دستور جمهورية العراق",
        "terms": [
            "الدستور",
            "دستور",
            "دستوري",
            "المساواه",
            "الحقوق",
            "الحريات",
            "مجلس النواب",
            "رئيس الجمهوريه",
        ],
    },
    "criminal": {
        "title": "قانون العقوبات العراقي",
        "terms": [
            "قانون العقوبات",
            "عقوبه",
            "جنايه",
            "جنحه",
            "قتل",
            "شروع",
            "سرقه",
            "تزوير",
            "احتيال",
            "جثه",
            "رصاص",
            "اعتداء",
        ],
    },
    "criminal-procedure": {
        "title": "قانون أصول المحاكمات الجزائية العراقي",
        "terms": [
            "اصول المحاكمات الجزائيه",
            "تحقيق",
            "قبض",
            "توقيف",
            "افراج",
            "ادعاء عام",
            "محكمه الجزاء",
        ],
    },
    "civil-procedure": {
        "title": "قانون المرافعات المدنية العراقي",
        "terms": [
            "مرافعات",
            "دعوي",
            "طعن",
            "استئناف",
            "تمييز",
            "تبليغ",
            "اختصاص",
            "اجراء",
            "تنفيذ",
        ],
    },
    "civil": {
        "title": "القانون المدني العراقي",
        "terms": [
            "القانون المدني",
            "عقد",
            "تعويض",
            "مسؤوليه",
            "التزام",
            "بيع",
            "ايجار",
            "ملكيه",
        ],
    },
    "personal-status": {
        "title": "قانون الأحوال الشخصية العراقي",
        "terms": [
            "احوال شخصيه",
            "زواج",
            "طلاق",
            "حضانه",
            "نفقه",
            "ارث",
            "وصيه",
        ],
    },
    "labor": {
        "title": "قانون العمل العراقي",
        "terms": [
            "قانون العمل",
            "عامل",
            "موظف",
            "اجر",
            "فصل",
            "خدمه",
            "راتب",
        ],
    },
}

QUESTION_TYPE_RULES: list[tuple[str, list[str]]] = [
    ("deadline", ["تقادم", "ميعاد", "مده", "مهله", "خلال كم", "كم يوم"]),
    ("jurisdiction", ["اختصاص", "محكمه مختصه", "جهه مختصه", "من يختص", "من المختص"]),
    ("procedure", ["دعوي", "اجراء", "تبليغ", "طعن", "استئناف", "تمييز", "مرافعه", "تنفيذ"]),
    ("evidence", ["اثبات", "دليل", "بينه", "شاهد", "قرينه", "اقرار"]),
    ("penalty", ["عقوبه", "جزاء", "يعاقب", "سجن", "غرامه", "اعدام"]),
    ("classification", ["تكييف", "وصف", "تصنيف", "هل يعتبر", "هل يعد", "ما الوصف", "ما التكييف"]),
    ("definition", ["ما هو", "ما معنى", "تعريف", "يقصد ب", "ماذا يعني"]),
]

QUESTION_TYPE_HINTS: dict[str, list[str]] = {
    "article_lookup": ["الماده", "نص", "حكم"],
    "deadline": ["ميعاد", "مده", "تقادم", "مهله"],
    "jurisdiction": ["اختصاص", "محكمه", "جهه", "ولايه"],
    "procedure": ["دعوي", "اجراء", "طعن", "استئناف", "تمييز", "تبليغ"],
    "evidence": ["اثبات", "دليل", "بينه", "شاهد", "قرينه"],
    "penalty": ["عقوبه", "جزاء", "يعاقب", "سجن", "غرامه"],
    "classification": ["تكييف", "وصف", "اركان", "مسؤوليه"],
    "definition": ["تعريف", "معني", "يقصد"],
    "general": ["حكم", "قانوني"],
}


class LegalQueryParser:
    def __init__(self, normalizer: TextNormalizer) -> None:
        self.normalizer = normalizer

    def parse(
        self,
        question: str,
        filters: RetrievalFilters | dict | None = None,
    ) -> ParsedLegalQuery:
        normalized = self.normalizer.normalize_search(question)
        article_number = self._extract_article_number(question)
        law_family, explicit_title = self._detect_law_family(question, normalized)
        question_type = self._detect_question_type(normalized, article_number)

        if isinstance(filters, dict):
            filters = RetrievalFilters(
                category=filters.get("category"),
                issuing_authority=filters.get("issuing_authority"),
                document_id=filters.get("document_id"),
            )

        tokens = self._expand_legal_tokens(normalized, self.normalizer.tokenize(question), law_family)
        focus_terms = self._build_focus_terms(
            tokens=tokens,
            article_number=article_number,
            law_family=law_family,
            question_type=question_type,
        )
        asks_for_binary_ruling = self._asks_for_binary_ruling(normalized)

        return ParsedLegalQuery(
            original_text=question,
            normalized_text=normalized,
            tokens=tokens,
            detected_article_number=article_number,
            explicit_title=explicit_title,
            filters=filters or RetrievalFilters(),
            detected_law_family=law_family,
            question_type=question_type,
            focus_terms=focus_terms,
            asks_for_binary_ruling=asks_for_binary_ruling,
        )

    def _extract_article_number(self, question: str) -> str | None:
        match = ARTICLE_REFERENCE_RE.search(question)
        if not match:
            return None
        return self.normalizer.canonicalize_article_number(match.group(1))

    def _detect_law_family(self, question: str, normalized: str) -> tuple[str | None, str | None]:
        if "الدستور" in question or "دستور" in question:
            return "constitutional", "دستور جمهورية العراق"

        best_family = None
        best_score = 0
        for family, rule in LAW_FAMILY_RULES.items():
            terms = rule["terms"]
            score = sum(1 for term in terms if term in normalized)
            if score > best_score:
                best_score = score
                best_family = family

        if best_family is None:
            return None, None
        return best_family, str(LAW_FAMILY_RULES[best_family]["title"])

    def _detect_question_type(self, normalized: str, article_number: str | None) -> str:
        if article_number:
            return "article_lookup"
        for question_type, patterns in QUESTION_TYPE_RULES:
            if self._contains_any(normalized, patterns):
                return question_type
        return "general"

    def _build_focus_terms(
        self,
        tokens: list[str],
        article_number: str | None,
        law_family: str | None,
        question_type: str,
    ) -> list[str]:
        expanded = list(tokens)
        expanded.extend(QUESTION_TYPE_HINTS.get(question_type, []))
        if article_number:
            expanded.append(article_number)
        if law_family:
            expanded.extend(LAW_FAMILY_RULES[law_family]["terms"][:4])

        deduplicated: list[str] = []
        for token in expanded:
            token = self.normalizer.normalize_search(token)
            if token and token not in deduplicated:
                deduplicated.append(token)
        return deduplicated

    def _expand_legal_tokens(
        self,
        normalized: str,
        tokens: list[str],
        law_family: str | None,
    ) -> list[str]:
        expanded = list(tokens)

        if self._contains_any(normalized, ["جثه", "فارق الحياه", "ميت"]) and self._contains_any(
            normalized,
            ["قتل", "رصاص", "اطلق", "اطلاق", "قصد"],
        ):
            expanded.extend(["شروع", "مستحيله", "التنفيذ", "قتل", "عمد"])

        if self._contains_any(normalized, ["قتل", "قتل عمد", "شروع"]):
            expanded.extend(["قانون", "العقوبات", "جزاء"])

        if self._contains_any(normalized, ["دعوي", "طعن", "استئناف", "تمييز", "اختصاص"]):
            expanded.extend(["اجراء", "محكمه", "ميعاد"])

        if self._contains_any(normalized, ["اثبات", "دليل", "بينه", "شاهد"]):
            expanded.extend(["قرينه", "اقرار"])

        if law_family:
            expanded.extend(LAW_FAMILY_RULES[law_family]["terms"][:3])

        deduplicated: list[str] = []
        for token in expanded:
            if token and token not in deduplicated:
                deduplicated.append(token)
        return deduplicated

    def _asks_for_binary_ruling(self, normalized: str) -> bool:
        return normalized.startswith("هل ") or self._contains_any(
            normalized,
            [" هل ", "يجوز", "يحق", "يعد", "يعتبر", "يمكن", "يلزم"],
        )

    def _contains_any(self, text: str, patterns: list[str]) -> bool:
        return any(pattern in text for pattern in patterns)
