from __future__ import annotations

import unittest
import uuid
from pathlib import Path

from iraqi_law_rag.bootstrap import create_container
from iraqi_law_rag.config import AppSettings
from iraqi_law_rag.interfaces.api.app import _build_document_asset_url, _resolve_document_asset_path


class PlatformFeatureTests(unittest.TestCase):
    def _build_container(self):
        project_root = Path(__file__).resolve().parents[1]
        temp_path = project_root / "storage" / "test-platform" / str(uuid.uuid4())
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
            database_path=temp_path / "platform.db",
            vector_backend="memory",
            vector_index_path=temp_path / "platform.index",
            vector_metadata_path=temp_path / "platform.index.json",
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
        return create_container(settings)

    def test_dashboard_search_and_consultation_features(self) -> None:
        container = self._build_container()
        documents = container.loader.load(
            container.settings.project_root / "data" / "seeds" / "iraqi_legal_sample.jsonl"
        )
        report = container.ingestion_service.ingest_documents(documents)

        self.assertTrue(report.job_id)
        jobs = container.repository.list_ingestion_jobs(limit=5)
        self.assertTrue(jobs)
        self.assertEqual(jobs[0].status, "completed")

        overview = container.repository.get_dashboard_overview()
        self.assertGreaterEqual(overview.total_documents, 3)
        self.assertGreater(overview.indexed_chunks, 0)
        self.assertGreaterEqual(overview.total_ingestion_jobs, 1)

        search_results = container.repository.search_documents("الدستور", limit=5)
        self.assertTrue(search_results)
        self.assertIn("دستور", search_results[0].title)

        consultation = container.repository.create_consultation("جلسة اختبار")
        container.repository.save_message(consultation.consultation_id, "user", "ما مضمون المادة 14؟")
        container.repository.save_message(
            consultation.consultation_id,
            "assistant",
            "المادة 14 تتعلق بالمساواة أمام القانون.",
            citations=[
                {
                    "citation_label": "دستور جمهورية العراق - المادة 14",
                    "quote": "العراقيون متساوون أمام القانون.",
                    "score": 0.92,
                }
            ],
            confidence_label="مرتفع",
            confidence_score=0.91,
        )

        stored = container.repository.get_consultation(consultation.consultation_id)
        self.assertIsNotNone(stored)
        self.assertEqual(stored.message_count, 2)

        messages = container.repository.list_messages(consultation.consultation_id)
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[1].confidence_label, "مرتفع")
        self.assertEqual(messages[1].citations[0]["citation_label"], "دستور جمهورية العراق - المادة 14")


    def test_document_asset_helpers_return_internal_asset_url(self) -> None:
        container = self._build_container()
        asset_relative_path = Path("storage") / "test-platform-assets" / f"{uuid.uuid4()}.pdf"
        asset_path = container.settings.project_root / asset_relative_path
        asset_path.parent.mkdir(parents=True, exist_ok=True)
        asset_path.write_bytes(b"%PDF-1.4 sample")

        document = container.loader.from_payload(
            {
                "document_id": "asset-doc:current",
                "source_id": "asset-doc",
                "title": "وثيقة قانونية أصلية",
                "category": "statute",
                "issuing_authority": "اختبار",
                "text": "المادة 1: نص قانوني. المادة 2: نص قانوني اخر.",
                "metadata": {
                    "asset_relative_path": asset_relative_path.as_posix(),
                    "asset_name": asset_path.name,
                },
            }
        )

        resolved_path = _resolve_document_asset_path(document, container.settings.project_root)
        self.assertEqual(resolved_path, asset_path.resolve())
        self.assertEqual(
            _build_document_asset_url(document, container.settings.project_root),
            f"/api/v1/documents/{document.document_id}/asset",
        )


if __name__ == "__main__":
    unittest.main()
