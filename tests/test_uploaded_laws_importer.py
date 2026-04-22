from __future__ import annotations

import json
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from iraqi_law_rag.infrastructure.importers.uploaded_laws import UploadedLawsImporter


def _sample_legal_text() -> str:
    return "\n\n".join(
        [
            f"المادة {index}: ينظم هذا النص القانوني اجراءات عراقية واضحة لحماية الحقوق والالتزامات."
            for index in range(1, 26)
        ]
    )


class UploadedLawsImporterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project_root = Path(__file__).resolve().parents[1]
        self.temp_root = self.project_root / "storage" / "test-importer" / str(uuid.uuid4())
        self.temp_root.mkdir(parents=True, exist_ok=True)
        self.source_dir = self.temp_root / "source"
        self.source_dir.mkdir(parents=True, exist_ok=True)
        self.assets_dir = self.temp_root / "assets"
        self.dataset_path = self.temp_root / "dataset.jsonl"
        self.importer = UploadedLawsImporter(project_root=self.project_root)

    def test_build_dataset_uses_uploaded_pdf_text_when_quality_is_good(self) -> None:
        pdf_path = self.source_dir / "قانون-الاثبات.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 sample")

        with patch.object(self.importer, "_extract_pdf_text", return_value=_sample_legal_text()):
            result = self.importer.build_dataset(
                source_dir=self.source_dir,
                dataset_path=self.dataset_path,
                assets_dir=self.assets_dir,
            )

        self.assertEqual(result.imported_documents, 1)
        self.assertFalse(result.used_fallback_for)
        payload = json.loads(self.dataset_path.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(payload["source_url"], f"/api/v1/documents/{payload['document_id']}/asset")
        self.assertEqual(payload["trust_level"], "official")
        self.assertEqual(payload["metadata"]["text_origin"], "uploaded-pdf")
        self.assertTrue((self.project_root / payload["metadata"]["asset_relative_path"]).is_file())

    def test_build_dataset_uses_fallback_text_for_low_quality_pdf(self) -> None:
        pdf_path = self.source_dir / "قانون العمل رقم 37 لسنة 2015.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 sample")

        with patch.object(self.importer, "_extract_pdf_text", return_value="abc 123"), patch.object(
            self.importer,
            "_fetch_fallback_text",
            return_value=_sample_legal_text(),
        ):
            result = self.importer.build_dataset(
                source_dir=self.source_dir,
                dataset_path=self.dataset_path,
                assets_dir=self.assets_dir,
            )

        self.assertEqual(result.imported_documents, 1)
        self.assertEqual(result.used_fallback_for, ["قانون العمل العراقي رقم 37 لسنة 2015"])
        payload = json.loads(self.dataset_path.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(payload["source_url"], "https://www.iraqilaws.com/2023/10/37-2015.html")
        self.assertEqual(payload["trust_level"], "trusted-secondary")
        self.assertEqual(payload["metadata"]["text_origin"], "trusted-secondary-html")


if __name__ == "__main__":
    unittest.main()
