from __future__ import annotations

import argparse
import sys
from pathlib import Path

from iraqi_law_rag.bootstrap import create_container
from iraqi_law_rag.infrastructure.importers.uploaded_laws import UploadedLawsImporter


def seed_demo() -> None:
    container = create_container()
    seed_path = container.settings.project_root / "data" / "seeds" / "iraqi_legal_sample.jsonl"
    documents = container.loader.load(seed_path)
    report = container.ingestion_service.ingest_documents(documents)
    print(
        f"Seeded {report.ingested_documents} documents, "
        f"created {report.created_chunks} chunks, skipped {report.skipped_duplicates} duplicates."
    )


def reindex() -> None:
    container = create_container()
    count = container.query_service.rebuild_index()
    print(f"Rebuilt vector index with {count} chunks.")


def import_uploaded_laws() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        description="Import uploaded Iraqi law PDF files into the project dataset and index."
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=Path.home() / "Desktop" / "القوانين العراقية",
        help="Directory that contains the uploaded Iraqi law PDF files.",
    )
    parser.add_argument(
        "--dataset-path",
        type=Path,
        default=None,
        help="Optional JSONL output path for the generated dataset.",
    )
    parser.add_argument(
        "--assets-dir",
        type=Path,
        default=None,
        help="Optional destination directory inside the project for copied PDF assets.",
    )
    parser.add_argument(
        "--skip-copy-assets",
        action="store_true",
        help="Generate the dataset without copying the original PDF assets into the project.",
    )
    args = parser.parse_args()

    container = create_container()
    importer = UploadedLawsImporter(project_root=container.settings.project_root)
    result = importer.build_dataset(
        source_dir=args.source_dir,
        dataset_path=args.dataset_path,
        assets_dir=args.assets_dir,
        copy_assets=not args.skip_copy_assets,
    )

    if result.imported_documents == 0:
        print(f"No laws were imported from {args.source_dir}.")
        if result.skipped_files:
            print(f"Skipped files: {', '.join(result.skipped_files)}")
        return

    documents = container.loader.load(result.dataset_path)
    report = container.ingestion_service.ingest_documents(documents)
    print(
        f"Imported {result.imported_documents} laws from {args.source_dir} into {result.dataset_path}. "
        f"Ingested {report.ingested_documents} documents, created {report.created_chunks} chunks, "
        f"skipped {report.skipped_duplicates} duplicates."
    )
    if result.assets_dir:
        print(f"Copied PDF assets into {result.assets_dir}.")
    if result.used_fallback_for:
        print(f"Used trusted fallback text for: {', '.join(result.used_fallback_for)}")
    if result.skipped_files:
        print(f"Skipped files: {', '.join(result.skipped_files)}")
