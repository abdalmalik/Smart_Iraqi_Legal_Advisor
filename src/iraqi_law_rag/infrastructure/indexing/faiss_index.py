from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from iraqi_law_rag.domain.exceptions import OptionalDependencyMissingError
from iraqi_law_rag.domain.models import RetrievalFilters, VectorRecord


class FaissVectorIndex:
    def __init__(self, dimension: int, index_path: Path, metadata_path: Path) -> None:
        try:
            import faiss  # type: ignore
            import numpy as np  # type: ignore
        except ImportError as exc:  # pragma: no cover - optional dependency path
            raise OptionalDependencyMissingError(
                "FAISS backend requested but `faiss`/`numpy` are not installed."
            ) from exc

        self.faiss = faiss
        self.np = np
        self.dimension = dimension
        self.index_path = index_path
        self.faiss_storage_path = self._resolve_faiss_storage_path(index_path)
        self.metadata_path = metadata_path
        self._next_numeric_id = 1
        self._id_map: dict[str, int] = {}
        self._metadata: dict[str, dict] = {}
        self.index = self.faiss.IndexIDMap2(self.faiss.IndexFlatIP(dimension))
        self._load()

    def upsert(self, records: list[VectorRecord]) -> None:
        for record in records:
            numeric_id = self._id_map.get(record.item_id)
            if numeric_id is None:
                numeric_id = self._next_numeric_id
                self._next_numeric_id += 1
                self._id_map[record.item_id] = numeric_id
            else:
                self.index.remove_ids(self.np.array([numeric_id], dtype="int64"))

            values = self.np.array([record.values], dtype="float32")
            identifiers = self.np.array([numeric_id], dtype="int64")
            self.index.add_with_ids(values, identifiers)
            self._metadata[record.item_id] = record.metadata
        self._persist()

    def search(
        self,
        query_vector: list[float],
        top_k: int,
        filters: RetrievalFilters | None = None,
    ) -> list[tuple[str, float, dict]]:
        if self.index.ntotal == 0:
            return []
        values = self.np.array([query_vector], dtype="float32")
        scores, identifiers = self.index.search(values, top_k * 3)
        reverse_id_map = {numeric: item_id for item_id, numeric in self._id_map.items()}
        results: list[tuple[str, float, dict]] = []
        for score, numeric_id in zip(scores[0].tolist(), identifiers[0].tolist()):
            if numeric_id == -1:
                continue
            item_id = reverse_id_map.get(numeric_id)
            if item_id is None:
                continue
            metadata = self._metadata.get(item_id, {})
            if filters and not self._matches_filters(metadata, filters):
                continue
            results.append((item_id, float(score), metadata))
            if len(results) >= top_k:
                break
        return results

    def reset(self) -> None:
        self.index = self.faiss.IndexIDMap2(self.faiss.IndexFlatIP(self.dimension))
        self._id_map.clear()
        self._metadata.clear()
        self._next_numeric_id = 1
        self._persist()

    def size(self) -> int:
        return int(self.index.ntotal)

    def _matches_filters(self, metadata: dict, filters: RetrievalFilters) -> bool:
        if filters.category and metadata.get("category") != filters.category:
            return False
        if filters.issuing_authority and metadata.get("issuing_authority") != filters.issuing_authority:
            return False
        if filters.document_id and metadata.get("document_id") != filters.document_id:
            return False
        return True

    def _load(self) -> None:
        if self.faiss_storage_path.exists():
            self.index = self.faiss.read_index(str(self.faiss_storage_path))
        if self.metadata_path.exists():
            payload = json.loads(self.metadata_path.read_text(encoding="utf-8"))
            self._id_map = {key: int(value) for key, value in payload.get("id_map", {}).items()}
            self._metadata = payload.get("metadata", {})
            self._next_numeric_id = int(payload.get("next_numeric_id", 1))

    def _persist(self) -> None:
        self.faiss_storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.faiss.write_index(self.index, str(self.faiss_storage_path))
        payload = {
            "id_map": self._id_map,
            "metadata": self._metadata,
            "next_numeric_id": self._next_numeric_id,
            "faiss_storage_path": str(self.faiss_storage_path),
        }
        self.metadata_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _resolve_faiss_storage_path(self, requested_path: Path) -> Path:
        try:
            str(requested_path).encode("ascii")
            return requested_path
        except UnicodeEncodeError:
            digest = hashlib.sha1(str(requested_path).encode("utf-8")).hexdigest()[:16]
            safe_dir = Path(tempfile.gettempdir()) / "iraqi-law-rag-faiss"
            return safe_dir / f"{digest}.index"
