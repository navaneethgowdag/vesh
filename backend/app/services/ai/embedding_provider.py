"""
TailorBird Embedding Provider Architecture.
Provides unified embedding generation for the Fashion Knowledge Base and RAG system.
Supports:
1. OpenAI text-embedding-3-small (when OPENAI_API_KEY is configured)
2. Deterministic Semantic Embedding Adapter (offline, zero-dependency, unit-normalized 384-d vectors)
"""

import math
import hashlib
import logging
from typing import List, Optional, Protocol
import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmbeddingProvider(Protocol):
    """Protocol for embedding generation models."""
    dimension: int

    def embed_text(self, text: str) -> List[float]:
        ...

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        ...


class DeterministicSemanticEmbeddingAdapter:
    """
    Offline, zero-network deterministic semantic vector encoder.
    Produces unit-normalized 384-dimensional dense vectors with high cosine similarity
    for related fashion concepts, garment categories, styling rules, and occasions.
    """
    dimension: int = 384

    # High-value fashion terms mapped to semantic concept buckets
    SEMANTIC_ANCHORS = {
        "capsule": 0, "essential": 0, "foundation": 0, "staple": 0, "ratio": 0,
        "formal": 1, "business": 1, "suit": 1, "blazer": 1, "tuxedo": 1, "tie": 1,
        "smart_casual": 2, "oxford": 2, "chino": 2, "loafers": 2, "collared": 2,
        "casual": 3, "everyday": 3, "denim": 3, "jeans": 3, "tshirt": 3, "sneakers": 3,
        "color": 4, "palette": 4, "monochromatic": 4, "complementary": 4, "neutral": 4, "accent": 4,
        "fabric": 5, "material": 5, "cotton": 5, "linen": 5, "wool": 5, "breathability": 5, "drape": 5,
        "outerwear": 6, "layering": 6, "jacket": 6, "coat": 6, "trench": 6, "cardigan": 6,
        "footwear": 7, "shoes": 7, "boots": 7, "sneaker": 7, "derby": 7, "loafer": 7,
        "versatility": 8, "longevity": 8, "cost_per_wear": 8, "investment": 8, "budget": 8,
        "traditional": 9, "ethnic": 9, "kurta": 9, "saree": 9, "festive": 9, "wedding": 9,
    }

    def _tokenize(self, text: str) -> List[str]:
        cleaned = "".join(c.lower() if c.isalnum() else " " for c in text)
        return [w for w in cleaned.split() if len(w) > 1]

    def _hash_token_to_indices(self, token: str, dim: int) -> List[tuple[int, float]]:
        """Maps a token to deterministic feature slots and signs."""
        h1 = int(hashlib.sha256(token.encode("utf-8")).hexdigest(), 16)
        h2 = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
        
        idx1 = h1 % dim
        sign1 = 1.0 if ((h1 >> 16) & 1) == 0 else -1.0
        
        idx2 = h2 % dim
        sign2 = 1.0 if ((h2 >> 16) & 1) == 0 else -1.0
        
        results = [(idx1, sign1), (idx2, sign2 * 0.5)]

        # Concept anchor boost
        for anchor_word, anchor_idx in self.SEMANTIC_ANCHORS.items():
            if anchor_word in token or token in anchor_word:
                slot = (anchor_idx * 37 + 13) % dim
                results.append((slot, 1.8))

        return results

    def embed_text(self, text: str) -> List[float]:
        if not text or not text.strip():
            return [0.0] * self.dimension

        vector = [0.0] * self.dimension
        tokens = self._tokenize(text)
        
        if not tokens:
            return [0.0] * self.dimension

        for token in tokens:
            for idx, weight in self._hash_token_to_indices(token, self.dimension):
                vector[idx] += weight

        # Also add character 3-grams for morphological resilience (e.g. blazer / blazers)
        for i in range(len(text) - 2):
            trigram = text[i:i+3].lower()
            if trigram.isalnum():
                h = int(hashlib.sha256(trigram.encode("utf-8")).hexdigest()[:8], 16)
                idx = h % self.dimension
                sign = 1.0 if (h & 1) == 0 else -1.0
                vector[idx] += sign * 0.15

        # L2 Unit Normalization
        norm = math.sqrt(sum(v * v for v in vector))
        if norm > 1e-9:
            vector = [v / norm for v in vector]
        return vector

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        return [self.embed_text(t) for t in texts]


class OpenAIEmbeddingAdapter:
    """
    OpenAI text-embedding-3-small adapter.
    Falls back gracefully to DeterministicSemanticEmbeddingAdapter on missing credentials or HTTP failures.
    """
    dimension: int = 1536

    def __init__(self, api_key: str, model: str = "text-embedding-3-small"):
        self.api_key = api_key
        self.model = model
        self._fallback = DeterministicSemanticEmbeddingAdapter()

    def embed_text(self, text: str) -> List[float]:
        batch = self.embed_batch([text])
        return batch[0] if batch else [0.0] * self.dimension

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        if not self.api_key or not self.api_key.strip():
            # Pad fallback 384-d vector to 1536-d or return deterministic vector
            return [self._fallback.embed_text(t) + [0.0] * (1536 - 384) for t in texts]

        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={
                        "Authorization": f"Bearer {self.api_key.strip()}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "input": texts,
                        "model": self.model,
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    return [item["embedding"] for item in data.get("data", [])]
                else:
                    logger.warning("OpenAI embedding API returned status %d: %s. Using fallback.", resp.status_code, resp.text)
        except Exception as e:
            logger.warning("Failed to call OpenAI embedding API: %s. Using fallback.", str(e))

        return [self._fallback.embed_text(t) + [0.0] * (1536 - 384) for t in texts]


def get_embedding_provider() -> EmbeddingProvider:
    """Factory to obtain the configured embedding provider."""
    provider_type = (settings.EMBEDDING_PROVIDER or "auto").lower()

    if provider_type == "openai" or (provider_type == "auto" and settings.OPENAI_API_KEY):
        return OpenAIEmbeddingAdapter(
            api_key=settings.OPENAI_API_KEY or "",
            model=settings.OPENAI_EMBEDDING_MODEL or "text-embedding-3-small",
        )
    return DeterministicSemanticEmbeddingAdapter()
