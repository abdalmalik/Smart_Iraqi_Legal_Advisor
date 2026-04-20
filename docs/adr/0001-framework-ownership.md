# ADR 0001: Framework Ownership Boundaries

## Status

Accepted

## Context

The platform must integrate Kotaemon, Haystack, LlamaIndex, and FAISS without allowing functional overlap to create technical debt.

## Decision

- Haystack owns orchestration of indexing and query pipelines.
- LlamaIndex owns ingestion abstractions and metadata-rich node conversion.
- FAISS owns dense vector indexing behind a local interface.
- Kotaemon is adapted at the UX-pattern layer, not embedded as the controlling runtime.

## Rationale

Haystack has the best explicit pipeline graph model for production composition. LlamaIndex has the best document and node semantics for legal ingestion. FAISS is the strongest fit for local high-performance dense retrieval. Kotaemon offers valuable interaction patterns, but embedding its app shell directly would duplicate orchestration responsibilities and increase coupling.

## Consequences

- The core domain remains portable and testable.
- Production mode can use Haystack/LlamaIndex/FAISS directly.
- MVP mode can still run through fallbacks when optional dependencies are unavailable.
- The UI can evolve independently of the orchestration runtime.

