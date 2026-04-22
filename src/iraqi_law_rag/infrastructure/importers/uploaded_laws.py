from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import fitz

from iraqi_law_rag.domain.models import LegalCategory, SourceTrust


_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_LETTER_RE = re.compile(r"[A-Za-z\u0600-\u06FF]")
_DIGIT_TRANSLATION = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_FILENAME_SPACING_RE = re.compile(r"[_\-]+")
_WHITESPACE_RE = re.compile(r"\s+")
_YEAR_RE = re.compile(r"سنة\s*(\d{4})")
_ARTICLE_BODY_RE = re.compile(r'"articleBody"\s*:\s*"((?:\\.|[^"\\])*)"', re.IGNORECASE | re.DOTALL)
_POST_BODY_RE = re.compile(r'<div[^>]+class="[^"]*post-body[^"]*"[^>]*>(.*?)</div>', re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_BREAK_RE = re.compile(r"<\s*br\s*/?\s*>", re.IGNORECASE)
_LOOKUP_NORMALIZER = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ؤ": "و",
        "ئ": "ي",
        "ى": "ي",
        "ة": "ه",
    }
)
_COMMENTARY_KEYWORDS = ("شرح", "سياسة", "إجرائية", "اجرائية", "دليل", "مبادئ", "دراسة")
_REGULATION_KEYWORDS = ("تعليمات", "نظام")
_SKIPPABLE_KEYWORDS = ("الوقائع العراقية",)

_FALLBACK_SOURCES: list[dict[str, object]] = [
    {
        "match_terms": ("قانون العمل", "37", "2015"),
        "title": "قانون العمل العراقي رقم 37 لسنة 2015",
        "url": "https://www.iraqilaws.com/2023/10/37-2015.html",
    },
    {
        "match_terms": ("قانون الاسلحه", "51", "2017"),
        "title": "قانون الاسلحة العراقي رقم 51 لسنة 2017",
        "url": "https://www.iraqilaws.com/2023/10/51-2017.html",
    },
    {
        "match_terms": ("بيع", "اموال الدوله"),
        "title": "قانون بيع وايجار اموال الدولة العراقية رقم 21 لسنة 2013 المعدل",
        "url": "https://www.iraqilaws.com/2023/10/21-2013.html",
    },
    {
        "match_terms": ("الخدمه", "التقاعد", "الامن الداخلي", "18", "2011"),
        "title": "قانون الخدمة والتقاعد لقوى الامن الداخلي العراقي رقم 18 لسنة 2011 المعدل",
        "url": "https://www.iraqilaws.com/2023/10/18-2011.html",
    },
    {
        "match_terms": ("تعويض المتضررين", "20", "2009"),
        "title": "قانون تعويض المتضررين العراقيين رقم 20 لسنة 2009 المعدل",
        "url": "https://www.iraqilaws.com/2023/10/20-2009.html",
    },
]


@dataclass(slots=True)
class ImportedLawRecord:
    payload: dict[str, object]
    used_fallback: bool
    quality: dict[str, float | int]


@dataclass(slots=True)
class UploadedLawImportResult:
    dataset_path: Path
    assets_dir: Path | None
    imported_documents: int
    used_fallback_for: list[str] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)


class UploadedLawsImporter:
    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root.resolve()

    def build_dataset(
        self,
        source_dir: Path,
        dataset_path: Path | None = None,
        assets_dir: Path | None = None,
        copy_assets: bool = True,
    ) -> UploadedLawImportResult:
        resolved_source_dir = source_dir.resolve()
        if not resolved_source_dir.is_dir():
            raise FileNotFoundError(f"Source directory was not found: {resolved_source_dir}")

        resolved_dataset_path = dataset_path or (
            self.project_root / "data" / "imports" / "iraqi_uploaded_laws.jsonl"
        )
        resolved_assets_dir = assets_dir or (
            self.project_root / "data" / "library_assets" / "uploaded_iraqi_laws"
        )
        resolved_assets_dir = resolved_assets_dir.resolve()

        resolved_dataset_path.parent.mkdir(parents=True, exist_ok=True)
        if copy_assets:
            try:
                resolved_assets_dir.relative_to(self.project_root)
            except ValueError as exc:
                raise ValueError("Assets directory must stay inside the project root.") from exc
            resolved_assets_dir.mkdir(parents=True, exist_ok=True)

        records: list[ImportedLawRecord] = []
        skipped_files: list[str] = []
        for pdf_path in sorted(resolved_source_dir.glob("*.pdf")):
            record = self._build_record(
                pdf_path=pdf_path,
                assets_dir=resolved_assets_dir if copy_assets else None,
            )
            if record is None:
                skipped_files.append(pdf_path.name)
                continue
            records.append(record)

        lines = [json.dumps(record.payload, ensure_ascii=False) for record in records]
        payload_text = "\n".join(lines)
        if payload_text:
            payload_text += "\n"
        resolved_dataset_path.write_text(payload_text, encoding="utf-8")

        return UploadedLawImportResult(
            dataset_path=resolved_dataset_path,
            assets_dir=resolved_assets_dir if copy_assets else None,
            imported_documents=len(records),
            used_fallback_for=[
                str(record.payload["title"]) for record in records if record.used_fallback
            ],
            skipped_files=skipped_files,
        )

    def _build_record(
        self,
        pdf_path: Path,
        assets_dir: Path | None,
    ) -> ImportedLawRecord | None:
        normalized_name = unicodedata.normalize("NFKC", pdf_path.name)
        title = self._build_title(normalized_name)
        if self._should_skip(title):
            return None

        asset_relative_path = self._copy_asset(pdf_path, assets_dir)
        extracted_text = self._extract_pdf_text(pdf_path)
        quality = self._measure_text_quality(extracted_text)

        fallback = self._find_fallback_source(normalized_name, title)
        source_url = self._build_internal_asset_url(title)
        text_origin = "uploaded-pdf"
        trust_level = SourceTrust.OFFICIAL.value
        text_coverage = "broad"

        if self._needs_fallback(quality) and fallback:
            try:
                fallback_text = self._fetch_fallback_text(fallback["url"])
            except RuntimeError:
                fallback_text = ""
            fallback_quality = self._measure_text_quality(fallback_text)
            if self._is_usable(fallback_text, fallback_quality):
                extracted_text = fallback_text
                quality = fallback_quality
                title = fallback.get("title", title)
                source_url = fallback["url"]
                text_origin = "trusted-secondary-html"
                trust_level = SourceTrust.TRUSTED_SECONDARY.value
                text_coverage = "broad" if self._is_readable(fallback_quality) else "partial"

        if trust_level == SourceTrust.OFFICIAL.value and not self._is_readable(quality):
            text_coverage = "best-effort"

        if not self._is_usable(extracted_text, quality):
            return None

        category = self._categorize_document(title)
        source_id = self._build_source_id(title, category)
        document_id = f"{source_id}:current"
        issuing_authority = self._resolve_issuing_authority(title, category)
        summary = self._build_summary(extracted_text, title)

        payload = {
            "document_id": document_id,
            "source_id": source_id,
            "title": title,
            "text": extracted_text,
            "category": category,
            "issuing_authority": issuing_authority,
            "jurisdiction": "IQ",
            "publication_date": None,
            "source_url": source_url,
            "version_id": "current",
            "trust_level": trust_level,
            "language": "ar",
            "summary": summary,
            "status": "active",
            "metadata": {
                "asset_relative_path": asset_relative_path,
                "asset_name": pdf_path.name,
                "original_file_name": pdf_path.name,
                "import_source": str(pdf_path),
                "text_origin": text_origin,
                "text_coverage": text_coverage,
                "text_quality": quality,
                "reference_url": str(fallback["url"]) if fallback else None,
            },
        }
        return ImportedLawRecord(
            payload=payload,
            used_fallback=text_origin == "trusted-secondary-html",
            quality=quality,
        )

    def _copy_asset(self, pdf_path: Path, assets_dir: Path | None) -> str | None:
        if assets_dir is None:
            return None
        target_path = assets_dir / pdf_path.name
        shutil.copy2(pdf_path, target_path)
        return target_path.resolve().relative_to(self.project_root).as_posix()

    def _extract_pdf_text(self, pdf_path: Path) -> str:
        with fitz.open(pdf_path) as document:
            pages = [page.get_text("text") for page in document]
        return self._clean_text("\n\n".join(pages))

    def _fetch_fallback_text(self, url: str) -> str:
        request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urlopen(request, timeout=20) as response:
                raw_html = response.read().decode("utf-8", errors="ignore")
        except (HTTPError, URLError) as exc:
            raise RuntimeError(f"Unable to fetch fallback legal source: {url}") from exc

        article_body = self._extract_article_body(raw_html)
        if not article_body:
            raise RuntimeError(f"No article body was found in fallback legal source: {url}")
        return self._clean_text(article_body)

    def _extract_article_body(self, raw_html: str) -> str:
        match = _ARTICLE_BODY_RE.search(raw_html)
        if match:
            return json.loads(f"\"{match.group(1)}\"")

        post_body = _POST_BODY_RE.search(raw_html)
        if post_body:
            html_body = _BREAK_RE.sub("\n", post_body.group(1))
            stripped = _TAG_RE.sub(" ", html_body)
            return html.unescape(stripped)
        return ""

    def _build_title(self, file_name: str) -> str:
        title = Path(file_name).stem
        title = unicodedata.normalize("NFKC", title)
        title = _FILENAME_SPACING_RE.sub(" ", title)
        title = _WHITESPACE_RE.sub(" ", title).strip()
        return title

    def _find_fallback_source(self, file_name: str, title: str) -> dict[str, object] | None:
        search_blob = self._normalize_lookup_text(f"{file_name} {title}")
        for fallback in _FALLBACK_SOURCES:
            terms = fallback.get("match_terms", ())
            if all(self._normalize_lookup_text(str(term)) in search_blob for term in terms):
                return fallback
        return None

    def _categorize_document(self, title: str) -> str:
        if any(keyword in title for keyword in _COMMENTARY_KEYWORDS):
            return LegalCategory.COMMENTARY.value
        if any(keyword in title for keyword in _REGULATION_KEYWORDS):
            return LegalCategory.REGULATION.value
        return LegalCategory.STATUTE.value

    def _resolve_issuing_authority(self, title: str, category: str) -> str:
        if category == LegalCategory.COMMENTARY.value:
            return "المكتبة القانونية العراقية"

        year = self._extract_year(title)
        if year and int(year) >= 2005:
            return "مجلس النواب العراقي"
        return "جمهورية العراق"

    def _build_source_id(self, title: str, category: str) -> str:
        normalized = unicodedata.normalize("NFKC", title).translate(_DIGIT_TRANSLATION)
        number_tokens = re.findall(r"\d+", normalized)
        suffix = hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:10]
        category_prefix = {
            LegalCategory.COMMENTARY.value: "uploaded-commentary",
            LegalCategory.REGULATION.value: "uploaded-regulation",
        }.get(category, "uploaded-law")
        if number_tokens:
            return f"{category_prefix}-{'-'.join(number_tokens[:2])}-{suffix}"
        return f"{category_prefix}-{suffix}"

    def _build_internal_asset_url(self, title: str) -> str:
        category = self._categorize_document(title)
        source_id = self._build_source_id(title, category)
        return f"/api/v1/documents/{source_id}:current/asset"

    def _extract_year(self, text: str) -> str | None:
        normalized = unicodedata.normalize("NFKC", text).translate(_DIGIT_TRANSLATION)
        match = _YEAR_RE.search(normalized)
        return match.group(1) if match else None

    def _clean_text(self, text: str) -> str:
        value = unicodedata.normalize("NFKC", text)
        value = value.replace("\u200f", "").replace("\u200e", "").replace("\ufeff", "")
        value = value.replace("\xa0", " ")
        value = re.sub(r"\r\n?", "\n", value)
        value = re.sub(r"[ \t]+\n", "\n", value)
        value = re.sub(r"\n{3,}", "\n\n", value)
        value = re.sub(
            r"(?m)^\s*(الصفحة الرئيسية|للقراءة عدد الكلمات:|وقت القراءة:|نبذة عن المقال:.*|الكاتب:.*)\s*$",
            "",
            value,
        )
        return value.strip()

    def _normalize_lookup_text(self, value: str) -> str:
        normalized = unicodedata.normalize("NFKC", value).translate(_DIGIT_TRANSLATION)
        normalized = normalized.translate(_LOOKUP_NORMALIZER)
        normalized = _FILENAME_SPACING_RE.sub(" ", normalized)
        normalized = _WHITESPACE_RE.sub(" ", normalized)
        return normalized.strip().lower()

    def _build_summary(self, text: str, title: str) -> str:
        compact = " ".join(text.split())
        if compact:
            summary = compact if len(compact) <= 220 else f"{compact[:220].rstrip()}..."
            return summary
        return f"نص قانوني مستورد من الملفات المرفوعة: {title}"

    def _measure_text_quality(self, text: str) -> dict[str, float | int]:
        compact = " ".join(text.split())
        letters = len(_LETTER_RE.findall(compact))
        arabic_letters = len(_ARABIC_RE.findall(compact))
        article_mentions = len(re.findall(r"المادة", compact))
        arabic_ratio = round(arabic_letters / max(letters, 1), 4)
        return {
            "characters": len(compact),
            "arabic_letters": arabic_letters,
            "letters": letters,
            "arabic_ratio": arabic_ratio,
            "article_mentions": article_mentions,
        }

    def _needs_fallback(self, quality: dict[str, float | int]) -> bool:
        return not self._is_readable(quality)

    def _is_readable(self, quality: dict[str, float | int]) -> bool:
        return (
            int(quality["characters"]) >= 1800
            and float(quality["arabic_ratio"]) >= 0.45
            and int(quality["article_mentions"]) >= 2
        )

    def _is_usable(self, text: str, quality: dict[str, float | int]) -> bool:
        if self._is_readable(quality):
            return True
        return int(quality["characters"]) >= 1000 and float(quality["arabic_ratio"]) >= 0.2

    def _should_skip(self, title: str) -> bool:
        return any(keyword in title for keyword in _SKIPPABLE_KEYWORDS)
