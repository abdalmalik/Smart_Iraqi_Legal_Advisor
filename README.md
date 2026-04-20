# Smart Iraqi Legal Advisor

An AI-powered Iraqi legal advisor platform designed to deliver accurate, context-aware legal assistance based on Iraqi law.

`Smart Iraqi Legal Advisor` is an Arabic-first retrieval-augmented application for indexing Iraqi legal materials, searching them, and serving evidence-backed answers through a FastAPI API and RTL web interface. The repository is organized as a production-minded engineering project, with clear boundaries between domain logic, application services, infrastructure adapters, interfaces, documentation, and tests.

> This project is intended to support legal research workflows and grounded legal information access. It should not be treated as a substitute for licensed legal counsel.

## Key Features

- Arabic-first legal text normalization and article-aware chunking
- Evidence-backed consultation flows with citations, confidence metadata, and insufficiency warnings
- Document ingestion, indexing, dashboard metrics, and consultation history
- Full-text search and administrative reindex endpoints
- Swappable retrieval stack with pure-Python fallback and optional Haystack, LlamaIndex, and FAISS integrations
- FastAPI backend plus a browser-based RTL web experience
- Container-friendly local deployment and reproducible sample seed data

## Tech Stack

- Python 3.11
- FastAPI and Uvicorn
- SQLite
- Optional Haystack, LlamaIndex, and FAISS integrations
- HTML, CSS, and JavaScript frontend assets
- `unittest`-driven test suite with pytest-compatible project configuration
- Docker and Docker Compose for local container runs

## Project Structure

```text
.
|-- data/
|   `-- seeds/                  # Sample Iraqi legal corpus used for local seeding
|-- docs/
|   |-- adr/                    # Architecture decision records
|   |-- api.md                  # API reference notes
|   `-- architecture.md         # Architecture overview
|-- scripts/                    # Local utility entrypoints
|-- sql/                        # Database schema
|-- src/iraqi_law_rag/
|   |-- application/            # Use cases and orchestration services
|   |-- domain/                 # Core entities, interfaces, and exceptions
|   |-- infrastructure/         # Storage, retrieval, indexing, and framework adapters
|   `-- interfaces/             # FastAPI and web interface layers
|-- tests/                      # Automated test coverage for core behavior
|-- .env.example                # Safe environment template
|-- Dockerfile
|-- docker-compose.yml
|-- Makefile
`-- pyproject.toml
```

## Getting Started

### Prerequisites

- Python 3.11 or newer
- `pip`
- Optional: `make`
- Optional: Docker and Docker Compose

### Local Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

To enable the optional production-oriented retrieval stack:

```powershell
python -m pip install -e ".[rag,dev]"
```

### Seed the Sample Corpus

```powershell
python scripts/seed_demo.py
```

### Run the Application

```powershell
uvicorn iraqi_law_rag.interfaces.api.app:create_app --factory --host 0.0.0.0 --port 8080 --reload
```

Open [http://localhost:8080](http://localhost:8080) after the server starts.

## Environment Variables

Copy `.env.example` to `.env` for local development. The example file is safe to commit; `.env` is intentionally ignored.

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_ENV` | `development` | Runtime mode label |
| `APP_NAME` | `Smart Iraqi Legal Advisor` | Public application name |
| `APP_NAME_AR` | `المستشار القانوني العراقي الذكي` | Arabic application label |
| `APP_HOST` | `0.0.0.0` | Bind host |
| `APP_PORT` | `8080` | Bind port |
| `APP_DATA_DIR` | `storage` | Runtime data directory |
| `APP_DATABASE_PATH` | `storage/iraqi_law_rag.db` | SQLite database path |
| `APP_VECTOR_BACKEND` | `auto` | Retrieval backend selector |
| `APP_VECTOR_INDEX_PATH` | `storage/iraqi_law_faiss.index` | Vector index artifact path |
| `APP_VECTOR_METADATA_PATH` | `storage/iraqi_law_faiss_meta.json` | Vector metadata artifact path |
| `APP_TOP_K` | `6` | Default retrieval depth |
| `APP_MIN_EVIDENCE_SCORE` | `0.42` | Evidence threshold |
| `APP_USE_HAYSTACK` | `true` | Enable Haystack integration when installed |
| `APP_USE_LLAMAINDEX` | `true` | Enable LlamaIndex integration when installed |
| `APP_REQUIRE_OFFICIAL_SOURCES` | `false` | Tighten evidence source requirements |
| `APP_ENABLE_SAMPLE_DATA` | `true` | Allow sample data bootstrap behavior |
| `APP_PUBLIC_BASE_URL` | `http://localhost:8080` | Public base URL for the app |

## Development Commands

```bash
make install
make install-rag
make seed
make reindex
make run
make test
make lint
```

## Docker

Build and run the stack with Docker Compose:

```bash
docker compose up --build
```

The compose file mounts `./storage` and `./data` into the container for local persistence and sample corpus access.

## Development Notes

- Runtime databases, vector indexes, logs, screenshots, caches, and other local artifacts are intentionally excluded from version control.
- The `reference/` directory is treated as local research material and is not part of the published source tree.
- The included sample corpus in `data/seeds/` is intended for local bootstrapping and demonstration, not as an authoritative production corpus.
- The base dependency set keeps local setup lightweight; the optional `rag` extra enables the fuller retrieval stack when those libraries are needed.
- Additional architecture details live in `docs/architecture.md` and the ADRs under `docs/adr/`.

## Contribution

Contributions are welcome. For substantial changes, open an issue or discussion first so implementation direction, legal-data assumptions, and retrieval behavior can be aligned before large patches land. Please include tests or documentation updates with behavior changes, and do not commit secrets, local databases, or machine-specific artifacts.

## License

This project is licensed under the MIT License. See `LICENSE` for details.
