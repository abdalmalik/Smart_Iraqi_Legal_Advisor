from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    return int(value)


def _float_env(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    return float(value)


@dataclass(slots=True)
class AppSettings:
    env: str
    name: str
    name_ar: str
    host: str
    port: int
    log_level: str
    default_language: str
    data_dir: Path
    database_path: Path
    vector_backend: str
    vector_index_path: Path
    vector_metadata_path: Path
    embedding_dim: int
    top_k: int
    min_evidence_score: float
    use_haystack: bool
    use_llamaindex: bool
    require_official_sources: bool
    enable_sample_data: bool
    public_base_url: str
    project_root: Path

    @classmethod
    def from_env(cls) -> "AppSettings":
        project_root = Path(__file__).resolve().parents[2]
        data_dir = project_root / os.getenv("APP_DATA_DIR", "storage")
        return cls(
            env=os.getenv("APP_ENV", "development"),
            name=os.getenv("APP_NAME", "Smart Iraqi Legal Advisor"),
            name_ar=os.getenv("APP_NAME_AR", "المستشار القانوني العراقي الذكي"),
            host=os.getenv("APP_HOST", "0.0.0.0"),
            port=_int_env("APP_PORT", 8080),
            log_level=os.getenv("APP_LOG_LEVEL", "INFO"),
            default_language=os.getenv("APP_DEFAULT_LANGUAGE", "ar"),
            data_dir=data_dir,
            database_path=project_root / os.getenv("APP_DATABASE_PATH", "storage/iraqi_law_rag.db"),
            vector_backend=os.getenv("APP_VECTOR_BACKEND", "auto"),
            vector_index_path=project_root
            / os.getenv("APP_VECTOR_INDEX_PATH", "storage/iraqi_law_faiss.index"),
            vector_metadata_path=project_root
            / os.getenv("APP_VECTOR_METADATA_PATH", "storage/iraqi_law_faiss_meta.json"),
            embedding_dim=_int_env("APP_EMBEDDING_DIM", 256),
            top_k=_int_env("APP_TOP_K", 6),
            min_evidence_score=_float_env("APP_MIN_EVIDENCE_SCORE", 0.42),
            use_haystack=_bool_env("APP_USE_HAYSTACK", True),
            use_llamaindex=_bool_env("APP_USE_LLAMAINDEX", True),
            require_official_sources=_bool_env("APP_REQUIRE_OFFICIAL_SOURCES", False),
            enable_sample_data=_bool_env("APP_ENABLE_SAMPLE_DATA", True),
            public_base_url=os.getenv("APP_PUBLIC_BASE_URL", "http://localhost:8080"),
            project_root=project_root,
        )

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.vector_index_path.parent.mkdir(parents=True, exist_ok=True)
        self.vector_metadata_path.parent.mkdir(parents=True, exist_ok=True)
