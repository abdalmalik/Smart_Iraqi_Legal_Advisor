# Architecture Overview

## Upstream Repository Audit

### Kotaemon

Best at:

- end-user RAG UX
- citation-first interaction patterns
- multi-document chat ergonomics
- inspectable evidence and retrieval warnings

Not chosen to own backend orchestration because:

- it is primarily a full application/UI foundation
- direct adoption would couple the platform to a Gradio-centric shell
- Haystack and LlamaIndex already cover the backend concerns more cleanly

### Haystack

Best at:

- explicit component graphs
- routing and branching
- production-ready orchestration
- evaluators and pluggable retrieval/generation components

Chosen to own orchestration because it gives the clearest control plane for query and indexing pipelines.

### LlamaIndex

Best at:

- document loaders and transformations
- `Document` and `Node` abstractions
- chunk relationship semantics
- metadata-rich indexing workflows

Chosen to own ingestion abstraction because Iraqi legal material benefits from article-level and clause-level node relationships.

### FAISS

Best at:

- efficient dense similarity search
- exact and approximate search modes
- upgrade path from exact `IndexFlatIP` to `IndexIVFFlat` or `IndexHNSWFlat`

Chosen as the primary vector backend behind a narrow interface.

## Ownership Matrix

| Layer | Primary owner | Notes |
|---|---|---|
| Ingestion loaders and node semantics | LlamaIndex | Wrapped behind `LlamaIndexLegalIngestionAdapter` |
| Query/index orchestration | Haystack | Optional production pipeline bridge |
| Vector store | FAISS | Wrapped by `VectorIndex` interface |
| UI patterns and citation interaction | Kotaemon concepts | Adapted into static web UI and response payloads |
| Core business rules | Local domain/application code | Keeps the system portable and testable |

## Service Boundaries

```mermaid
flowchart LR
    A["Admin Ingestion UI / API"] --> B["Ingestion Service"]
    B --> C["Arabic Normalization + Legal Chunking"]
    C --> D["Metadata Store (SQLite)"]
    C --> E["Embedding Provider"]
    E --> F["VectorIndex Interface"]
    F --> G["FAISS Adapter or Fallback Index"]
    H["Chat UI / API"] --> I["Query Service"]
    I --> J["Query Parser + Filters"]
    J --> D
    J --> G
    I --> K["Hybrid Retriever + Reranker"]
    K --> L["Grounded Answer Generator"]
    L --> H
```

## Data Flow

1. A legal source arrives through ingestion API, seed script, or future OCR/file loader.
2. The document is normalized, hashed, enriched with source metadata, and segmented into article and clause chunks.
3. Chunks are stored in SQLite for auditability and filterable metadata retrieval.
4. Chunks are embedded and indexed via the vector backend abstraction.
5. A user query is normalized and parsed for article references, law titles, and category hints.
6. Retrieval combines direct article lookup, lexical overlap, dense similarity, and reranking.
7. The answer generator produces Arabic output with separated evidence, explanation, warnings, and disclaimer.

## Deployment Model

### MVP

- single FastAPI process
- SQLite metadata store
- local FAISS index
- static RTL frontend served by the API process

### Production Evolution

- API service behind reverse proxy
- separate ingestion worker
- object storage for source files
- durable relational DB for metadata
- FAISS shard strategy or alternate vector backend behind the same interface
- observability stack scraping `/internal/metrics`

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Arabic legal text is noisy and inconsistently formatted | Weak retrieval | normalization + article-aware parsing + explicit metadata |
| Framework overlap creates duplicated logic | Tech debt | ADR-backed single-owner boundaries |
| Weak retrieval causes hallucination | Legal risk | evidence gating and explicit insufficiency responses |
| FAISS exact index becomes expensive at scale | Latency growth | abstracted backend with IVF/HNSW migration path |
| Versioned laws overwrite each other | Audit loss | document and chunk version metadata |

