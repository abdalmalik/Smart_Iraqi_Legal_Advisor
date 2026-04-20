from __future__ import annotations

import hashlib
import math

from iraqi_law_rag.domain.protocols import TextNormalizer


class HashEmbeddingProvider:
    def __init__(self, normalizer: TextNormalizer, dimension: int = 256) -> None:
        self.normalizer = normalizer
        self.dimension = dimension

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        tokens = self.normalizer.tokenize(text)
        if not tokens:
            return vector

        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=16).digest()
            for offset in range(0, 16, 4):
                slot = int.from_bytes(digest[offset : offset + 4], "big") % self.dimension
                sign = 1.0 if digest[offset] % 2 == 0 else -1.0
                vector[slot] += sign

        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

