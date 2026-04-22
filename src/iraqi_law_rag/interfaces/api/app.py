from __future__ import annotations

from pathlib import Path

from iraqi_law_rag.application.dto import QueryRequest
from iraqi_law_rag.bootstrap import create_container
from iraqi_law_rag.domain.exceptions import AppError
from iraqi_law_rag.domain.models import (
    Consultation,
    ConsultationMessage,
    IngestionJob,
    LegalDocument,
    RetrievalFilters,
)
from iraqi_law_rag.interfaces.api.schemas import (
    ChatQueryRequestModel,
    CreateConsultationRequestModel,
    CreateDocumentRequestModel,
    IngestDocumentsRequestModel,
    SendConsultationMessageRequestModel,
)


def create_app():
    try:
        from fastapi import FastAPI, HTTPException, Query, Request
        from fastapi.exceptions import RequestValidationError
        from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
        from fastapi.staticfiles import StaticFiles
    except ImportError as exc:  # pragma: no cover - optional dependency path
        raise RuntimeError(
            "FastAPI runtime dependencies are not installed. Install the project with base dependencies."
        ) from exc

    container = create_container()
    static_dir = Path(__file__).resolve().parents[1] / "web" / "static"

    app = FastAPI(
        title=container.settings.name,
        description=container.settings.name_ar,
        version="0.2.0",
    )
    app.state.container = container
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError):
        return JSONResponse(status_code=400, content={"error": exc.__class__.__name__, "message": str(exc)})

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content={"error": "ValidationError", "message": str(exc)})

    @app.get("/")
    async def index():
        return FileResponse(static_dir / "index.html")

    @app.get("/internal/healthz")
    async def healthz():
        return {"status": "ok"}

    @app.get("/internal/readyz")
    async def readyz():
        repository = app.state.container.repository
        overview = repository.get_dashboard_overview()
        return {
            "status": "ready",
            "documents": len(repository.list_documents()),
            "chunks": len(repository.list_chunks()),
            "consultations": overview.total_consultations,
            "messages": overview.total_messages,
        }

    @app.get("/internal/metrics")
    async def metrics():
        return PlainTextResponse(app.state.container.metrics.render_prometheus())

    @app.get("/api/v1/dashboard/overview")
    async def dashboard_overview():
        overview = app.state.container.repository.get_dashboard_overview()
        return {
            "total_documents": overview.total_documents,
            "total_consultations": overview.total_consultations,
            "total_messages": overview.total_messages,
            "categories_count": overview.categories_count,
            "indexed_chunks": overview.indexed_chunks,
            "total_ingestion_jobs": overview.total_ingestion_jobs,
        }

    @app.get("/api/v1/dashboard/categories")
    async def dashboard_categories():
        return {
            "categories": [
                {"category": stat.category, "count": stat.count}
                for stat in app.state.container.repository.list_category_stats()
            ]
        }

    @app.get("/api/v1/dashboard/recent-consultations")
    async def dashboard_recent_consultations(limit: int = Query(default=5, ge=1, le=25)):
        consultations = app.state.container.repository.list_recent_consultations(limit=limit)
        return {"consultations": [_serialize_consultation(item) for item in consultations]}

    @app.get("/api/v1/consultations")
    async def list_consultations(
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ):
        consultations = app.state.container.repository.list_consultations(limit=limit, offset=offset)
        return {"consultations": [_serialize_consultation(item) for item in consultations]}

    @app.post("/api/v1/consultations")
    async def create_consultation(payload: CreateConsultationRequestModel):
        consultation = app.state.container.repository.create_consultation(payload.title)
        return _serialize_consultation(consultation)

    @app.get("/api/v1/consultations/{consultation_id}")
    async def get_consultation(consultation_id: str):
        consultation = app.state.container.repository.get_consultation(consultation_id)
        if consultation is None:
            raise HTTPException(status_code=404, detail="Consultation not found")
        return _serialize_consultation(consultation)

    @app.delete("/api/v1/consultations/{consultation_id}")
    async def delete_consultation(consultation_id: str):
        deleted = app.state.container.repository.delete_consultation(consultation_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Consultation not found")
        return {"deleted": True}

    @app.get("/api/v1/consultations/{consultation_id}/messages")
    async def list_consultation_messages(consultation_id: str):
        consultation = app.state.container.repository.get_consultation(consultation_id)
        if consultation is None:
            raise HTTPException(status_code=404, detail="Consultation not found")
        messages = app.state.container.repository.list_messages(consultation_id)
        return {
            "consultation": _serialize_consultation(consultation),
            "messages": [_serialize_message(item) for item in messages],
        }

    @app.post("/api/v1/consultations/{consultation_id}/messages")
    async def send_consultation_message(consultation_id: str, payload: SendConsultationMessageRequestModel):
        consultation = app.state.container.repository.get_consultation(consultation_id)
        if consultation is None:
            raise HTTPException(status_code=404, detail="Consultation not found")
        result = app.state.container.query_service.ask(
            QueryRequest(
                question=payload.question,
                conversation_id=consultation_id,
                consultation_title=consultation.title,
            )
        )
        return _serialize_query_result(result)

    @app.get("/api/v1/documents")
    async def list_documents(
        category: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ):
        documents = app.state.container.repository.list_documents(
            category=category,
            limit=limit,
            offset=offset,
        )
        return {
            "documents": [
                _serialize_document(document, project_root=app.state.container.settings.project_root)
                for document in documents
            ]
        }

    @app.get("/api/v1/documents/{document_id}")
    async def get_document(document_id: str):
        document = app.state.container.repository.get_document(document_id)
        if document is None:
            raise HTTPException(status_code=404, detail="Document not found")
        return _serialize_document(document, project_root=app.state.container.settings.project_root)

    @app.get("/api/v1/documents/{document_id}/asset")
    async def get_document_asset(document_id: str):
        document = app.state.container.repository.get_document(document_id)
        if document is None:
            raise HTTPException(status_code=404, detail="Document not found")
        asset_path = _resolve_document_asset_path(
            document=document,
            project_root=app.state.container.settings.project_root,
        )
        if asset_path is None or not asset_path.is_file():
            raise HTTPException(status_code=404, detail="Document asset not found")
        asset_name = str(document.metadata.get("asset_name") or asset_path.name)
        return FileResponse(asset_path, filename=asset_name, media_type="application/pdf")

    @app.post("/api/v1/documents")
    async def create_document(payload: CreateDocumentRequestModel):
        document = app.state.container.loader.from_payload(payload.model_dump())
        report = app.state.container.ingestion_service.ingest_documents([document])
        stored_document = app.state.container.repository.get_document(document.document_id)
        return {
            "document": (
                _serialize_document(
                    stored_document,
                    project_root=app.state.container.settings.project_root,
                )
                if stored_document
                else None
            ),
            "report": {
                "job_id": report.job_id,
                "ingested_documents": report.ingested_documents,
                "skipped_duplicates": report.skipped_duplicates,
                "created_chunks": report.created_chunks,
                "framework_notes": report.framework_notes,
            },
        }

    @app.delete("/api/v1/documents/{document_id}")
    async def delete_document(document_id: str):
        deleted = app.state.container.repository.delete_document(document_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Document not found")
        rebuilt = app.state.container.query_service.rebuild_index()
        return {"deleted": True, "rebuilt_chunks": rebuilt}

    @app.get("/api/v1/search")
    async def search_documents(
        q: str = Query(default="", alias="q"),
        category: str | None = None,
        limit: int = Query(default=20, ge=1, le=100),
    ):
        results = app.state.container.repository.search_documents(q, category=category, limit=limit)
        return {
            "query": q,
            "results": [
                {
                    "document_id": item.document_id,
                    "title": item.title,
                    "category": item.category,
                    "summary": item.summary,
                    "issuing_authority": item.issuing_authority,
                    "publication_date": item.publication_date,
                    "source_url": item.source_url,
                    "article_count": item.article_count,
                    "score": item.score,
                }
                for item in results
            ],
        }

    @app.get("/api/v1/ingestion/jobs")
    async def list_ingestion_jobs(limit: int = Query(default=10, ge=1, le=50)):
        jobs = app.state.container.repository.list_ingestion_jobs(limit=limit)
        return {"jobs": [_serialize_job(job) for job in jobs]}

    @app.post("/api/v1/chat/query")
    async def chat_query(payload: ChatQueryRequestModel):
        result = app.state.container.query_service.ask(
            QueryRequest(
                question=payload.question,
                conversation_id=payload.conversation_id,
                consultation_title=payload.consultation_title,
                filters=RetrievalFilters(
                    category=payload.filters.category if payload.filters else None,
                    issuing_authority=payload.filters.issuing_authority if payload.filters else None,
                    document_id=payload.filters.document_id if payload.filters else None,
                ),
            )
        )
        return _serialize_query_result(result)

    @app.post("/api/v1/ingestion/documents")
    async def ingest_documents(payload: IngestDocumentsRequestModel):
        documents = [
            app.state.container.loader.from_payload(document.model_dump())
            for document in payload.documents
        ]
        report = app.state.container.ingestion_service.ingest_documents(documents)
        return {
            "job_id": report.job_id,
            "ingested_documents": report.ingested_documents,
            "skipped_duplicates": report.skipped_duplicates,
            "created_chunks": report.created_chunks,
            "framework_notes": report.framework_notes,
        }

    @app.post("/api/v1/admin/reindex")
    async def reindex():
        rebuilt = app.state.container.query_service.rebuild_index()
        return {"rebuilt_chunks": rebuilt}

    return app


def _serialize_query_result(result) -> dict:
    return {
        "consultation_id": result.consultation_id,
        "user_message_id": result.user_message_id,
        "assistant_message_id": result.assistant_message_id,
        "answer": {
            "answer_text": result.answer.answer_text,
            "assistant_explanation": result.answer.assistant_explanation,
            "insufficient_evidence": result.answer.insufficient_evidence,
            "confidence_label": result.answer.confidence_label,
            "confidence_score": result.answer.confidence_score,
            "warnings": result.answer.warnings,
            "direct_answer": result.answer.direct_answer,
            "authority_level": result.answer.authority_level,
            "answer_mode": result.answer.answer_mode,
            "disclaimer": result.answer.disclaimer,
        },
        "evidences": [
            {
                "chunk_id": evidence.chunk_id,
                "citation_label": evidence.citation_label,
                "quote": evidence.quote,
                "score": evidence.score,
                "source_url": evidence.source_url,
            }
            for evidence in result.answer.evidences
        ],
        "retrieved_chunks": [
            {
                "chunk_id": hit.chunk.chunk_id,
                "citation_label": hit.chunk.citation_label,
                "article_number": hit.chunk.article_number,
                "clause_label": hit.chunk.clause_label,
                "text": hit.chunk.text,
                "strategy": hit.strategy,
                "score": round(hit.score, 4),
                "metadata": hit.chunk.metadata,
                "reasons": hit.reasons,
            }
            for hit in result.retrieved_chunks
        ],
        "ui_hints": result.ui_hints,
    }


def _serialize_document(
    document: LegalDocument | None,
    project_root: Path | None = None,
) -> dict | None:
    if document is None:
        return None
    asset_url = _build_document_asset_url(document, project_root) if project_root else None
    return {
        "document_id": document.document_id,
        "source_id": document.source_id,
        "title": document.title,
        "summary": document.summary,
        "category": document.category,
        "issuing_authority": document.issuing_authority,
        "jurisdiction": document.jurisdiction,
        "publication_date": document.publication_date,
        "source_url": document.source_url,
        "version_id": document.version_id,
        "trust_level": document.trust_level,
        "language": document.language,
        "article_count": document.article_count,
        "status": document.status,
        "asset_url": asset_url,
        "asset_name": document.metadata.get("asset_name"),
        "metadata": document.metadata,
        "created_at": document.created_at,
        "updated_at": document.updated_at,
        "last_indexed_at": document.last_indexed_at,
    }


def _build_document_asset_url(
    document: LegalDocument,
    project_root: Path | None,
) -> str | None:
    if project_root is None:
        return None
    asset_path = _resolve_document_asset_path(document=document, project_root=project_root)
    if asset_path is None or not asset_path.is_file():
        return None
    return f"/api/v1/documents/{document.document_id}/asset"


def _resolve_document_asset_path(
    document: LegalDocument,
    project_root: Path,
) -> Path | None:
    raw_relative_path = document.metadata.get("asset_relative_path")
    if not isinstance(raw_relative_path, str) or not raw_relative_path.strip():
        return None

    resolved_project_root = project_root.resolve()
    candidate = (resolved_project_root / raw_relative_path).resolve()
    try:
        candidate.relative_to(resolved_project_root)
    except ValueError:
        return None
    return candidate


def _serialize_consultation(consultation: Consultation) -> dict:
    return {
        "consultation_id": consultation.consultation_id,
        "title": consultation.title,
        "status": consultation.status,
        "message_count": consultation.message_count,
        "created_at": consultation.created_at,
        "updated_at": consultation.updated_at,
    }


def _serialize_message(message: ConsultationMessage) -> dict:
    return {
        "message_id": message.message_id,
        "consultation_id": message.consultation_id,
        "role": message.role,
        "content": message.content,
        "citations": message.citations,
        "confidence_label": message.confidence_label,
        "confidence_score": message.confidence_score,
        "created_at": message.created_at,
    }


def _serialize_job(job: IngestionJob) -> dict:
    return {
        "job_id": job.job_id,
        "submitted_documents": job.submitted_documents,
        "processed_documents": job.processed_documents,
        "skipped_duplicates": job.skipped_duplicates,
        "created_chunks": job.created_chunks,
        "status": job.status,
        "notes": job.notes,
        "created_at": job.created_at,
        "completed_at": job.completed_at,
    }
