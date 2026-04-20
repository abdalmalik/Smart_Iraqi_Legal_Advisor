# API Contract

## Dashboard

### `GET /api/v1/dashboard/overview`

Returns top-level platform metrics.

Example response:

```json
{
  "total_documents": 3,
  "total_consultations": 12,
  "total_messages": 146,
  "categories_count": 2,
  "indexed_chunks": 11,
  "total_ingestion_jobs": 1
}
```

### `GET /api/v1/dashboard/categories`

Returns category distribution for indexed legal documents.

### `GET /api/v1/dashboard/recent-consultations`

Returns the latest consultation sessions for the dashboard.

## Consultations

### `POST /api/v1/consultations`

Request:

```json
{
  "title": "استشارة حول المساواة أمام القانون"
}
```

Response:

```json
{
  "consultation_id": "dd108451-c090-46c9-a766-9ec41c6dedd4",
  "title": "استشارة حول المساواة أمام القانون",
  "status": "open",
  "message_count": 0,
  "created_at": "2026-04-20T09:35:59.920000+00:00",
  "updated_at": "2026-04-20T09:35:59.920000+00:00"
}
```

### `GET /api/v1/consultations`

Lists consultation sessions with pagination.

### `GET /api/v1/consultations/{consultation_id}`

Returns metadata for a single consultation.

### `DELETE /api/v1/consultations/{consultation_id}`

Deletes a consultation and its messages.

### `GET /api/v1/consultations/{consultation_id}/messages`

Returns session messages in chronological order.

### `POST /api/v1/consultations/{consultation_id}/messages`

Request:

```json
{
  "question": "ما الذي تقرره المادة 14 من الدستور العراقي؟"
}
```

Response:

```json
{
  "consultation_id": "dd108451-c090-46c9-a766-9ec41c6dedd4",
  "user_message_id": "8ad7...",
  "assistant_message_id": "bc91...",
  "answer": {
    "direct_answer": "وفق دستور جمهورية العراق لسنة 2005 - المادة 14...",
    "answer_text": "...",
    "assistant_explanation": "...",
    "insufficient_evidence": false,
    "confidence_label": "مرتفع",
    "confidence_score": 0.88,
    "authority_level": "رسمي مباشر",
    "answer_mode": "article_lookup",
    "warnings": [
      "manual_legal_review_recommended"
    ],
    "disclaimer": "..."
  },
  "evidences": [
    {
      "chunk_id": "iraq-constitution-2005:current:14:article",
      "citation_label": "دستور جمهورية العراق لسنة 2005 - المادة 14",
      "quote": "...",
      "score": 1.3,
      "source_url": "https://..."
    }
  ],
  "retrieved_chunks": [
    {
      "chunk_id": "iraq-constitution-2005:current:14:article",
      "citation_label": "دستور جمهورية العراق لسنة 2005 - المادة 14",
      "article_number": "14",
      "strategy": "exact+question_type+lexical+dense",
      "score": 1.3,
      "metadata": {},
      "reasons": []
    }
  ],
  "ui_hints": {
    "low_retrieval_warning": false
  }
}
```

## Chat Compatibility Endpoint

### `POST /api/v1/chat/query`

Backward-compatible single-call query endpoint.

Request:

```json
{
  "question": "ما الذي تقرره المادة 14 من الدستور العراقي؟",
  "conversation_id": "demo-session",
  "consultation_title": "استشارة سريعة",
  "filters": {
    "category": "constitution"
  }
}
```

## Documents

### `GET /api/v1/documents`

Lists indexed document metadata.

Optional query params:

- `category`
- `limit`
- `offset`

### `GET /api/v1/documents/{document_id}`

Returns one indexed document.

### `POST /api/v1/documents`

Adds and indexes one legal document.

Request:

```json
{
  "title": "دستور جمهورية العراق",
  "source_id": "constitution-2005",
  "category": "constitution",
  "issuing_authority": "وزارة الخارجية العراقية",
  "source_url": "https://mofa.gov.iq/...",
  "summary": "أبرز النصوص الدستورية العراقية",
  "text": "المادة (13)..."
}
```

Response shape:

```json
{
  "document": {
    "document_id": "constitution-2005:current",
    "title": "دستور جمهورية العراق",
    "summary": "أبرز النصوص الدستورية العراقية",
    "article_count": 4
  },
  "report": {
    "job_id": "6f5a...",
    "ingested_documents": 1,
    "skipped_duplicates": 0,
    "created_chunks": 4,
    "framework_notes": {
      "llamaindex_nodes": 0
    }
  }
}
```

### `DELETE /api/v1/documents/{document_id}`

Deletes a document and rebuilds the vector index.

## Search

### `GET /api/v1/search?q=...`

Runs full-text search across the legal library.

Example response:

```json
{
  "query": "الدستور",
  "results": [
    {
      "document_id": "iraq-constitution-2005:current",
      "title": "دستور جمهورية العراق لسنة 2005",
      "category": "constitution",
      "summary": "...",
      "issuing_authority": "وزارة الخارجية العراقية",
      "publication_date": "2005-10-15",
      "source_url": "https://...",
      "article_count": 4,
      "score": 0.79
    }
  ]
}
```

## Ingestion Operations

### `POST /api/v1/ingestion/documents`

Bulk-ingests an array of legal documents.

### `GET /api/v1/ingestion/jobs`

Returns the latest ingestion jobs for operational inspection.

### `POST /api/v1/admin/reindex`

Triggers a rebuild of the vector index from the persisted chunk store.

## Internal Endpoints

- `GET /internal/healthz`
- `GET /internal/readyz`
- `GET /internal/metrics`
