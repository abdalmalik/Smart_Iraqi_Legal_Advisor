from __future__ import annotations

from pathlib import Path

from iraqi_law_rag.bootstrap import create_container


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

