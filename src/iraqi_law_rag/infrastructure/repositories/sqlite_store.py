from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from iraqi_law_rag.domain.models import (
    CategoryStat,
    Consultation,
    ConsultationMessage,
    DashboardOverview,
    DocumentSearchResult,
    IngestionJob,
    LegalChunk,
    LegalDocument,
    RetrievalFilters,
)


class SQLiteLegalRepository:
    def __init__(self, database_path: Path, schema_path: Path) -> None:
        self.database_path = database_path
        self.schema_path = schema_path
        self._fts_enabled = False
        self._initialize()

    def upsert_document(self, document: LegalDocument) -> None:
        now = self._now()
        summary = document.summary or self._build_summary(document.text)
        metadata = {**document.metadata, "summary": summary, "article_count": document.article_count}
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO documents (
                    document_id, source_id, title, summary, category, issuing_authority, jurisdiction,
                    publication_date, source_url, version_id, trust_level, status, article_count,
                    checksum, language, text, metadata_json, created_at, updated_at, last_indexed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    source_id = excluded.source_id,
                    title = excluded.title,
                    summary = excluded.summary,
                    category = excluded.category,
                    issuing_authority = excluded.issuing_authority,
                    jurisdiction = excluded.jurisdiction,
                    publication_date = excluded.publication_date,
                    source_url = excluded.source_url,
                    version_id = excluded.version_id,
                    trust_level = excluded.trust_level,
                    status = excluded.status,
                    article_count = excluded.article_count,
                    checksum = excluded.checksum,
                    language = excluded.language,
                    text = excluded.text,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at,
                    last_indexed_at = excluded.last_indexed_at
                """,
                (
                    document.document_id,
                    document.source_id,
                    document.title,
                    summary,
                    document.category,
                    document.issuing_authority,
                    document.jurisdiction,
                    document.publication_date,
                    document.source_url,
                    document.version_id,
                    document.trust_level,
                    document.status,
                    max(document.article_count, 0),
                    document.checksum,
                    document.language,
                    document.text,
                    json.dumps(metadata, ensure_ascii=False),
                    document.created_at or now,
                    document.updated_at or now,
                    document.last_indexed_at or now,
                ),
            )
            self._sync_document_search_index(connection, document.document_id, document.title, summary, document.text)

    def find_document_by_checksum(self, checksum: str) -> LegalDocument | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE checksum = ? LIMIT 1",
                (checksum,),
            ).fetchone()
        return self._row_to_document(row) if row else None

    def replace_chunks(self, document_id: str, chunks: list[LegalChunk]) -> None:
        now = self._now()
        article_count = sum(1 for chunk in chunks if chunk.hierarchy_level == "article") or len(chunks)
        with self._connect() as connection:
            connection.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
            if chunks:
                connection.executemany(
                    """
                    INSERT INTO chunks (
                        chunk_id, document_id, article_number, clause_label, hierarchy_level,
                        citation_label, title, text, normalized_text, tokens_json, metadata_json,
                        checksum, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            chunk.chunk_id,
                            chunk.document_id,
                            chunk.article_number,
                            chunk.clause_label,
                            chunk.hierarchy_level,
                            chunk.citation_label,
                            chunk.title,
                            chunk.text,
                            chunk.normalized_text,
                            json.dumps(chunk.tokens, ensure_ascii=False),
                            json.dumps(chunk.metadata, ensure_ascii=False),
                            chunk.checksum,
                            now,
                        )
                        for chunk in chunks
                    ],
                )
            connection.execute(
                """
                UPDATE documents
                SET article_count = ?, updated_at = ?, last_indexed_at = ?
                WHERE document_id = ?
                """,
                (article_count, now, now, document_id),
            )

    def list_chunks(self, filters: RetrievalFilters | None = None) -> list[LegalChunk]:
        query = "SELECT * FROM chunks"
        clauses = []
        parameters: list[str] = []
        if filters:
            if filters.document_id:
                clauses.append("document_id = ?")
                parameters.append(filters.document_id)
            if filters.category:
                clauses.append("json_extract(metadata_json, '$.category') = ?")
                parameters.append(filters.category)
            if filters.issuing_authority:
                clauses.append("json_extract(metadata_json, '$.issuing_authority') = ?")
                parameters.append(filters.issuing_authority)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY title, article_number, clause_label"
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [self._row_to_chunk(row) for row in rows]

    def list_documents(
        self,
        category: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[LegalDocument]:
        query = "SELECT * FROM documents"
        parameters: list[Any] = []
        if category:
            query += " WHERE category = ?"
            parameters.append(category)
        query += " ORDER BY updated_at DESC, title ASC"
        if limit is not None:
            query += " LIMIT ? OFFSET ?"
            parameters.extend([limit, offset])
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [self._row_to_document(row) for row in rows]

    def get_document(self, document_id: str) -> LegalDocument | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM documents WHERE document_id = ? LIMIT 1",
                (document_id,),
            ).fetchone()
        return self._row_to_document(row) if row else None

    def delete_document(self, document_id: str) -> bool:
        with self._connect() as connection:
            deleted = connection.execute(
                "DELETE FROM documents WHERE document_id = ?",
                (document_id,),
            ).rowcount
            self._delete_document_search_index(connection, document_id)
        return bool(deleted)

    def search_documents(
        self,
        query: str,
        category: str | None = None,
        limit: int = 20,
    ) -> list[DocumentSearchResult]:
        normalized_query = " ".join(query.split())
        if not normalized_query:
            return [self._document_to_search_result(document, 0.0) for document in self.list_documents(category=category, limit=limit)]

        if self._fts_enabled:
            try:
                return self._search_documents_fts(normalized_query, category, limit)
            except sqlite3.OperationalError:
                self._fts_enabled = False

        return self._search_documents_fallback(normalized_query, category, limit)

    def ensure_consultation(
        self,
        consultation_id: str,
        title: str | None = None,
    ) -> Consultation:
        existing = self.get_consultation(consultation_id)
        if existing is not None:
            return existing

        now = self._now()
        resolved_title = title.strip() if title and title.strip() else "استشارة قانونية جديدة"
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO consultations (consultation_id, title, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (consultation_id, resolved_title, "open", now, now),
            )
        return Consultation(
            consultation_id=consultation_id,
            title=resolved_title,
            status="open",
            created_at=now,
            updated_at=now,
            message_count=0,
        )

    def create_consultation(self, title: str | None = None) -> Consultation:
        consultation_id = str(uuid.uuid4())
        return self.ensure_consultation(consultation_id, title=title)

    def get_consultation(self, consultation_id: str) -> Consultation | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT
                    c.consultation_id,
                    c.title,
                    c.status,
                    c.created_at,
                    c.updated_at,
                    CAST(COUNT(m.message_id) AS INTEGER) AS message_count
                FROM consultations c
                LEFT JOIN messages m ON m.consultation_id = c.consultation_id
                WHERE c.consultation_id = ?
                GROUP BY c.consultation_id
                """,
                (consultation_id,),
            ).fetchone()
        return self._row_to_consultation(row) if row else None

    def list_consultations(self, limit: int = 20, offset: int = 0) -> list[Consultation]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    c.consultation_id,
                    c.title,
                    c.status,
                    c.created_at,
                    c.updated_at,
                    CAST(COUNT(m.message_id) AS INTEGER) AS message_count
                FROM consultations c
                LEFT JOIN messages m ON m.consultation_id = c.consultation_id
                GROUP BY c.consultation_id
                ORDER BY c.updated_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        return [self._row_to_consultation(row) for row in rows]

    def list_recent_consultations(self, limit: int = 5) -> list[Consultation]:
        return self.list_consultations(limit=limit, offset=0)

    def delete_consultation(self, consultation_id: str) -> bool:
        with self._connect() as connection:
            deleted = connection.execute(
                "DELETE FROM consultations WHERE consultation_id = ?",
                (consultation_id,),
            ).rowcount
        return bool(deleted)

    def save_message(
        self,
        consultation_id: str,
        role: str,
        content: str,
        citations: list[dict[str, object]] | None = None,
        confidence_label: str | None = None,
        confidence_score: float | None = None,
    ) -> ConsultationMessage:
        consultation = self.ensure_consultation(consultation_id)
        message_id = str(uuid.uuid4())
        now = self._now()
        citations_payload = json.dumps(citations or [], ensure_ascii=False) if citations is not None else None
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO messages (
                    message_id, consultation_id, role, content, citations_json,
                    confidence_label, confidence_score, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    consultation.consultation_id,
                    role,
                    content,
                    citations_payload,
                    confidence_label,
                    confidence_score,
                    now,
                ),
            )
            connection.execute(
                "UPDATE consultations SET updated_at = ? WHERE consultation_id = ?",
                (now, consultation.consultation_id),
            )
        return ConsultationMessage(
            message_id=message_id,
            consultation_id=consultation.consultation_id,
            role=role,
            content=content,
            created_at=now,
            citations=citations or [],
            confidence_label=confidence_label,
            confidence_score=confidence_score,
        )

    def list_messages(self, consultation_id: str) -> list[ConsultationMessage]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM messages
                WHERE consultation_id = ?
                ORDER BY created_at ASC
                """,
                (consultation_id,),
            ).fetchall()
        return [self._row_to_message(row) for row in rows]

    def save_turn(self, conversation_id: str, question: str, answer_text: str) -> None:
        consultation = self.ensure_consultation(conversation_id, title=self._build_consultation_title(question))
        self.save_message(consultation.consultation_id, "user", question)
        self.save_message(consultation.consultation_id, "assistant", answer_text)

    def get_dashboard_overview(self) -> DashboardOverview:
        with self._connect() as connection:
            total_documents = self._count(connection, "documents")
            total_consultations = self._count(connection, "consultations")
            total_messages = self._count(connection, "messages")
            indexed_chunks = self._count(connection, "chunks")
            total_ingestion_jobs = self._count(connection, "ingestion_jobs")
            categories_count = connection.execute(
                "SELECT COUNT(DISTINCT category) AS count FROM documents",
            ).fetchone()["count"]
        return DashboardOverview(
            total_documents=int(total_documents or 0),
            total_consultations=int(total_consultations or 0),
            total_messages=int(total_messages or 0),
            categories_count=int(categories_count or 0),
            indexed_chunks=int(indexed_chunks or 0),
            total_ingestion_jobs=int(total_ingestion_jobs or 0),
        )

    def list_category_stats(self) -> list[CategoryStat]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT category, CAST(COUNT(*) AS INTEGER) AS count
                FROM documents
                GROUP BY category
                ORDER BY count DESC, category ASC
                """,
            ).fetchall()
        return [CategoryStat(category=row["category"], count=int(row["count"] or 0)) for row in rows]

    def create_ingestion_job(self, submitted_documents: int) -> IngestionJob:
        job_id = str(uuid.uuid4())
        now = self._now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO ingestion_jobs (
                    job_id, submitted_documents, processed_documents, skipped_duplicates,
                    created_chunks, status, notes_json, created_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (job_id, submitted_documents, 0, 0, 0, "running", "{}", now, None),
            )
        return IngestionJob(
            job_id=job_id,
            submitted_documents=submitted_documents,
            processed_documents=0,
            skipped_duplicates=0,
            created_chunks=0,
            status="running",
            notes={},
            created_at=now,
            completed_at=None,
        )

    def update_ingestion_job(
        self,
        job_id: str,
        processed_documents: int,
        skipped_duplicates: int,
        created_chunks: int,
        status: str,
        notes: dict[str, object] | None = None,
    ) -> None:
        completed_at = self._now() if status in {"completed", "failed"} else None
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE ingestion_jobs
                SET processed_documents = ?, skipped_duplicates = ?, created_chunks = ?,
                    status = ?, notes_json = ?, completed_at = COALESCE(?, completed_at)
                WHERE job_id = ?
                """,
                (
                    processed_documents,
                    skipped_duplicates,
                    created_chunks,
                    status,
                    json.dumps(notes or {}, ensure_ascii=False),
                    completed_at,
                    job_id,
                ),
            )

    def list_ingestion_jobs(self, limit: int = 10) -> list[IngestionJob]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM ingestion_jobs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row_to_job(row) for row in rows]

    def _initialize(self) -> None:
        schema = self.schema_path.read_text(encoding="utf-8")
        with self._connect() as connection:
            connection.executescript(schema)
            self._migrate_schema(connection)
            self._migrate_legacy_conversations(connection)
            self._ensure_indexes(connection)
            self._setup_search_index(connection)
            self._rebuild_search_index(connection)

    def _migrate_schema(self, connection: sqlite3.Connection) -> None:
        self._ensure_column(connection, "documents", "summary", "TEXT")
        self._ensure_column(connection, "documents", "status", "TEXT NOT NULL DEFAULT 'active'")
        self._ensure_column(connection, "documents", "article_count", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column(connection, "documents", "updated_at", "TEXT")
        self._ensure_column(connection, "documents", "last_indexed_at", "TEXT")

        connection.execute(
            """
            UPDATE documents
            SET
                summary = COALESCE(summary, substr(replace(replace(text, char(13), ' '), char(10), ' '), 1, 220)),
                status = COALESCE(status, 'active'),
                article_count = CASE
                    WHEN article_count IS NULL OR article_count = 0 THEN (
                        SELECT COUNT(*)
                        FROM chunks
                        WHERE chunks.document_id = documents.document_id
                          AND chunks.hierarchy_level = 'article'
                    )
                    ELSE article_count
                END,
                updated_at = COALESCE(updated_at, created_at),
                last_indexed_at = COALESCE(last_indexed_at, created_at)
            """
        )

        if not self._table_exists(connection, "consultations"):
            connection.execute(
                """
                CREATE TABLE consultations (
                    consultation_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

        if not self._table_exists(connection, "messages"):
            connection.execute(
                """
                CREATE TABLE messages (
                    message_id TEXT PRIMARY KEY,
                    consultation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    citations_json TEXT,
                    confidence_label TEXT,
                    confidence_score REAL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(consultation_id) REFERENCES consultations(consultation_id) ON DELETE CASCADE
                )
                """
            )

        if not self._table_exists(connection, "ingestion_jobs"):
            connection.execute(
                """
                CREATE TABLE ingestion_jobs (
                    job_id TEXT PRIMARY KEY,
                    submitted_documents INTEGER NOT NULL,
                    processed_documents INTEGER NOT NULL DEFAULT 0,
                    skipped_duplicates INTEGER NOT NULL DEFAULT 0,
                    created_chunks INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    notes_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                )
                """
            )

    def _migrate_legacy_conversations(self, connection: sqlite3.Connection) -> None:
        if not self._table_exists(connection, "conversations"):
            return

        existing_messages = self._count(connection, "messages")
        if int(existing_messages or 0) > 0:
            return

        rows = connection.execute(
            """
            SELECT conversation_id, question, answer_text, created_at
            FROM conversations
            ORDER BY created_at ASC
            """
        ).fetchall()
        if not rows:
            return

        seen_consultations: set[str] = set()
        for row in rows:
            consultation_id = row["conversation_id"]
            if consultation_id not in seen_consultations:
                title = self._build_consultation_title(row["question"])
                connection.execute(
                    """
                    INSERT OR IGNORE INTO consultations (
                        consultation_id, title, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (consultation_id, title, "open", row["created_at"], row["created_at"]),
                )
                seen_consultations.add(consultation_id)

            created_at = row["created_at"] or self._now()
            connection.execute(
                """
                INSERT INTO messages (
                    message_id, consultation_id, role, content, citations_json,
                    confidence_label, confidence_score, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    consultation_id,
                    "user",
                    row["question"],
                    None,
                    None,
                    None,
                    created_at,
                ),
            )
            connection.execute(
                """
                INSERT INTO messages (
                    message_id, consultation_id, role, content, citations_json,
                    confidence_label, confidence_score, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    consultation_id,
                    "assistant",
                    row["answer_text"],
                    None,
                    None,
                    None,
                    created_at,
                ),
            )
            connection.execute(
                "UPDATE consultations SET updated_at = ? WHERE consultation_id = ?",
                (created_at, consultation_id),
            )

    def _setup_search_index(self, connection: sqlite3.Connection) -> None:
        try:
            connection.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts
                USING fts5(document_id UNINDEXED, title, summary, text, tokenize='unicode61')
                """
            )
            self._fts_enabled = True
        except sqlite3.OperationalError:
            self._fts_enabled = False

    def _ensure_indexes(self, connection: sqlite3.Connection) -> None:
        statements = [
            "CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON chunks(document_id)",
            "CREATE INDEX IF NOT EXISTS idx_chunks_article_number ON chunks(article_number)",
            "CREATE INDEX IF NOT EXISTS idx_documents_source_id ON documents(source_id)",
            "CREATE INDEX IF NOT EXISTS idx_documents_category_status ON documents(category, status)",
            "CREATE INDEX IF NOT EXISTS idx_documents_updated_at ON documents(updated_at)",
            "CREATE INDEX IF NOT EXISTS idx_consultations_updated_at ON consultations(updated_at)",
            "CREATE INDEX IF NOT EXISTS idx_messages_consultation_created_at ON messages(consultation_id, created_at)",
            "CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_created_at ON ingestion_jobs(created_at)",
        ]
        for statement in statements:
            connection.execute(statement)

    def _rebuild_search_index(self, connection: sqlite3.Connection) -> None:
        if not self._fts_enabled:
            return
        connection.execute("DELETE FROM documents_fts")
        rows = connection.execute("SELECT document_id, title, summary, text FROM documents").fetchall()
        connection.executemany(
            "INSERT INTO documents_fts (document_id, title, summary, text) VALUES (?, ?, ?, ?)",
            [
                (
                    row["document_id"],
                    row["title"],
                    row["summary"] or "",
                    row["text"],
                )
                for row in rows
            ],
        )

    def _sync_document_search_index(
        self,
        connection: sqlite3.Connection,
        document_id: str,
        title: str,
        summary: str,
        text: str,
    ) -> None:
        if not self._fts_enabled:
            return
        connection.execute("DELETE FROM documents_fts WHERE document_id = ?", (document_id,))
        connection.execute(
            "INSERT INTO documents_fts (document_id, title, summary, text) VALUES (?, ?, ?, ?)",
            (document_id, title, summary, text),
        )

    def _delete_document_search_index(self, connection: sqlite3.Connection, document_id: str) -> None:
        if not self._fts_enabled:
            return
        connection.execute("DELETE FROM documents_fts WHERE document_id = ?", (document_id,))

    def _search_documents_fts(
        self,
        query: str,
        category: str | None,
        limit: int,
    ) -> list[DocumentSearchResult]:
        fts_query = " ".join(part for part in query.split() if part)
        sql = """
            SELECT d.*, bm25(documents_fts, 8.0, 3.0, 1.0) AS rank
            FROM documents_fts
            JOIN documents d ON d.document_id = documents_fts.document_id
            WHERE documents_fts MATCH ?
        """
        parameters: list[Any] = [fts_query]
        if category:
            sql += " AND d.category = ?"
            parameters.append(category)
        sql += " ORDER BY rank ASC LIMIT ?"
        parameters.append(limit)

        with self._connect() as connection:
            rows = connection.execute(sql, parameters).fetchall()

        results: list[DocumentSearchResult] = []
        for row in rows:
            rank = float(row["rank"] or 0.0)
            score = round(1.0 / (1.0 + abs(rank)), 4)
            results.append(self._row_to_search_result(row, score))
        return results

    def _search_documents_fallback(
        self,
        query: str,
        category: str | None,
        limit: int,
    ) -> list[DocumentSearchResult]:
        like = f"%{query}%"
        sql = """
            SELECT *
            FROM documents
            WHERE (title LIKE ? OR text LIKE ? OR COALESCE(summary, '') LIKE ?)
        """
        parameters: list[Any] = [like, like, like]
        if category:
            sql += " AND category = ?"
            parameters.append(category)
        sql += " ORDER BY updated_at DESC LIMIT ?"
        parameters.append(limit)

        with self._connect() as connection:
            rows = connection.execute(sql, parameters).fetchall()

        lowered = query.lower()
        results: list[DocumentSearchResult] = []
        for row in rows:
            haystack = " ".join(
                [
                    row["title"] or "",
                    row["summary"] or "",
                    row["text"] or "",
                ]
            ).lower()
            score = 0.25
            if lowered in (row["title"] or "").lower():
                score += 0.45
            score += min(0.3, haystack.count(lowered) * 0.08)
            results.append(self._row_to_search_result(row, round(min(score, 0.99), 4)))
        return results

    def _document_to_search_result(self, document: LegalDocument, score: float) -> DocumentSearchResult:
        return DocumentSearchResult(
            document_id=document.document_id,
            title=document.title,
            category=document.category,
            summary=document.summary or self._build_summary(document.text),
            issuing_authority=document.issuing_authority,
            publication_date=document.publication_date,
            source_url=document.source_url,
            article_count=document.article_count,
            score=score,
        )

    def _count(self, connection: sqlite3.Connection, table_name: str) -> int:
        row = connection.execute(f"SELECT COUNT(*) AS count FROM {table_name}").fetchone()
        return int(row["count"] or 0)

    def _ensure_column(
        self,
        connection: sqlite3.Connection,
        table_name: str,
        column_name: str,
        column_definition: str,
    ) -> None:
        if not self._table_exists(connection, table_name):
            return
        columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()}
        if column_name in columns:
            return
        connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}")

    def _table_exists(self, connection: sqlite3.Connection, table_name: str) -> bool:
        row = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type IN ('table', 'view')
              AND name = ?
            """,
            (table_name,),
        ).fetchone()
        return row is not None

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.database_path))
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _row_to_document(self, row: sqlite3.Row) -> LegalDocument:
        metadata = self._load_json(row["metadata_json"], default={})
        return LegalDocument(
            document_id=row["document_id"],
            source_id=row["source_id"],
            title=row["title"],
            category=row["category"],
            issuing_authority=row["issuing_authority"],
            jurisdiction=row["jurisdiction"],
            publication_date=row["publication_date"],
            source_url=row["source_url"],
            version_id=row["version_id"],
            trust_level=row["trust_level"],
            language=row["language"],
            text=row["text"],
            checksum=row["checksum"],
            metadata=metadata,
            summary=row["summary"],
            article_count=int(row["article_count"] or 0),
            status=row["status"] or "active",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            last_indexed_at=row["last_indexed_at"],
        )

    def _row_to_chunk(self, row: sqlite3.Row) -> LegalChunk:
        return LegalChunk(
            chunk_id=row["chunk_id"],
            document_id=row["document_id"],
            title=row["title"],
            article_number=row["article_number"],
            clause_label=row["clause_label"],
            hierarchy_level=row["hierarchy_level"],
            citation_label=row["citation_label"],
            text=row["text"],
            normalized_text=row["normalized_text"],
            tokens=self._load_json(row["tokens_json"], default=[]),
            checksum=row["checksum"],
            metadata=self._load_json(row["metadata_json"], default={}),
        )

    def _row_to_consultation(self, row: sqlite3.Row) -> Consultation:
        return Consultation(
            consultation_id=row["consultation_id"],
            title=row["title"],
            status=row["status"] or "open",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            message_count=int(row["message_count"] or 0),
        )

    def _row_to_message(self, row: sqlite3.Row) -> ConsultationMessage:
        return ConsultationMessage(
            message_id=row["message_id"],
            consultation_id=row["consultation_id"],
            role=row["role"],
            content=row["content"],
            created_at=row["created_at"],
            citations=self._load_json(row["citations_json"], default=[]),
            confidence_label=row["confidence_label"],
            confidence_score=row["confidence_score"],
        )

    def _row_to_job(self, row: sqlite3.Row) -> IngestionJob:
        return IngestionJob(
            job_id=row["job_id"],
            submitted_documents=int(row["submitted_documents"] or 0),
            processed_documents=int(row["processed_documents"] or 0),
            skipped_duplicates=int(row["skipped_duplicates"] or 0),
            created_chunks=int(row["created_chunks"] or 0),
            status=row["status"],
            notes=self._load_json(row["notes_json"], default={}),
            created_at=row["created_at"],
            completed_at=row["completed_at"],
        )

    def _row_to_search_result(self, row: sqlite3.Row, score: float) -> DocumentSearchResult:
        summary = row["summary"] or self._build_summary(row["text"])
        return DocumentSearchResult(
            document_id=row["document_id"],
            title=row["title"],
            category=row["category"],
            summary=summary,
            issuing_authority=row["issuing_authority"],
            publication_date=row["publication_date"],
            source_url=row["source_url"],
            article_count=int(row["article_count"] or 0),
            score=score,
        )

    def _load_json(self, raw_value: str | None, default: Any) -> Any:
        if not raw_value:
            return default
        try:
            return json.loads(raw_value)
        except json.JSONDecodeError:
            return default

    def _build_summary(self, text: str) -> str:
        compact = " ".join(text.split())
        if len(compact) <= 220:
            return compact
        return f"{compact[:220].rstrip()}..."

    def _build_consultation_title(self, question: str) -> str:
        compact = " ".join(question.split())
        if len(compact) <= 72:
            return compact or "استشارة قانونية جديدة"
        return f"{compact[:72].rstrip()}..."

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()
