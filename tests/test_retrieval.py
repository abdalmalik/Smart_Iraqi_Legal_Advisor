from __future__ import annotations

import unittest
import uuid
from pathlib import Path

from iraqi_law_rag.application.dto import QueryRequest
from iraqi_law_rag.bootstrap import create_container
from iraqi_law_rag.config import AppSettings


class RetrievalFlowTests(unittest.TestCase):
    def _build_container(self):
        project_root = Path(__file__).resolve().parents[1]
        temp_path = project_root / "storage" / "test-artifacts" / str(uuid.uuid4())
        temp_path.mkdir(parents=True, exist_ok=True)
        settings = AppSettings(
            env="test",
            name="test",
            name_ar="اختبار",
            host="127.0.0.1",
            port=8080,
            log_level="INFO",
            default_language="ar",
            data_dir=temp_path,
            database_path=temp_path / "test.db",
            vector_backend="memory",
            vector_index_path=temp_path / "test.index",
            vector_metadata_path=temp_path / "test.index.json",
            embedding_dim=128,
            top_k=6,
            min_evidence_score=0.42,
            use_haystack=False,
            use_llamaindex=False,
            require_official_sources=False,
            enable_sample_data=True,
            public_base_url="http://localhost:8080",
            project_root=project_root,
        )
        container = create_container(settings)
        documents = container.loader.load(settings.project_root / "data" / "seeds" / "iraqi_legal_sample.jsonl")
        container.ingestion_service.ingest_documents(documents)
        return container

    def test_article_lookup_returns_expected_material(self) -> None:
        container = self._build_container()
        result = container.query_service.ask(
            QueryRequest(question="ما الذي تقرره المادة 14 من الدستور العراقي؟")
        )
        self.assertFalse(result.answer.insufficient_evidence)
        self.assertTrue(result.answer.evidences)
        self.assertIn("الخلاصة المباشرة", result.answer.answer_text)
        self.assertIn("الأساس القانوني المسترجع", result.answer.answer_text)
        self.assertIn("المادة 14", result.answer.answer_text)
        self.assertIn("وفق", result.answer.direct_answer)

    def test_impossible_homicide_query_gets_specific_classification(self) -> None:
        container = self._build_container()
        result = container.query_service.ask(
            QueryRequest(
                question=(
                    "إذا أطلق شخص النار بقصد القتل لكن الرصاصة أصابت جثة شخص كان قد فارق الحياة "
                    "دون علمه، فما التكييف القانوني وفق القانون العراقي؟"
                )
            )
        )
        self.assertFalse(result.answer.insufficient_evidence)
        self.assertIn("النتيجة", result.answer.answer_text)
        self.assertIn("شروع في قتل عمد", result.answer.answer_text)
        self.assertIn("مستحيلة التنفيذ", result.answer.answer_text)
        self.assertIn("الجواب الأقرب قانوناً", result.answer.direct_answer)


if __name__ == "__main__":
    unittest.main()
