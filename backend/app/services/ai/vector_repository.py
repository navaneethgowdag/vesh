"""
TailorBird Vector Repository & Fashion Knowledge Storage.
Handles vector embedding indexing, similarity scoring, and document chunk retrieval.
Features:
- Standardized cosine similarity search with score ranking and thresholding.
- Graceful persistence: queries PostgreSQL fashion_knowledge_chunks when table is present,
  with transparent fallback to pre-indexed curated editorial knowledge in memory.
- Category filtering and citation formatting for RAG generation.
"""

import math
import logging
from typing import List, Dict, Any, Optional
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import inspect

from app.models.fashion_knowledge import FashionKnowledgeDocument, FashionKnowledgeChunk
from app.services.ai.embedding_provider import get_embedding_provider, EmbeddingProvider
from app.services.ai.fashion_knowledge_corpus import CURATED_FASHION_DOCUMENTS

logger = logging.getLogger(__name__)


def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    """Computes cosine similarity between two float vectors."""
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    norm1 = math.sqrt(sum(a * a for a in v1))
    norm2 = math.sqrt(sum(b * b for b in v2))
    if norm1 < 1e-9 or norm2 < 1e-9:
        return 0.0
    return max(-1.0, min(1.0, dot / (norm1 * norm2)))


def _keyword_overlap_boost(query: str, title: str, content: str, metadata: Optional[Dict[str, Any]]) -> float:
    """Compute a small bounded lexical/metadata tie-breaker boost in [0.0, 0.15]."""
    q_tokens = {w for w in query.lower().split() if len(w) > 3}
    if not q_tokens:
        return 0.0
    haystack_parts = [title.lower(), content.lower()]
    if isinstance(metadata, dict):
        for v in metadata.values():
            if isinstance(v, list):
                haystack_parts.extend(str(item).lower() for item in v)
            elif isinstance(v, str):
                haystack_parts.append(v.lower())
    haystack = " ".join(haystack_parts)
    hits = sum(1 for tok in q_tokens if tok in haystack)
    return min(0.15, (hits / max(len(q_tokens), 1)) * 0.15)


class VectorRepository:
    # Class-level cache of embedded chunks: List[Dict[str, Any]]
    _IN_MEMORY_CHUNKS: Optional[List[Dict[str, Any]]] = None

    def __init__(self, db: Optional[Session] = None, embedding_provider: Optional[EmbeddingProvider] = None):
        self.db = db
        self.embedder = embedding_provider or get_embedding_provider()
        self._ensure_cache_initialized()

    def _has_db_table(self) -> bool:
        if not self.db:
            return False
        try:
            insp = inspect(self.db.bind)
            return "fashion_knowledge_chunks" in insp.get_table_names()
        except Exception:
            return False

    def _ensure_cache_initialized(self) -> None:
        """Pre-embeds and indexes curated fashion knowledge chunks in memory for fast retrieval."""
        if VectorRepository._IN_MEMORY_CHUNKS is not None:
            return

        chunks: List[Dict[str, Any]] = []
        for doc in CURATED_FASHION_DOCUMENTS:
            doc_title = doc.get("title", "")
            doc_source = doc.get("source", "TailorBird Editorial Guild")
            category = doc.get("category", "general")
            for idx, ch in enumerate(doc.get("chunks", [])):
                content = ch.get("content", "")
                ch_title = ch.get("title", f"{doc_title} (Part {idx + 1})")
                emb = self.embedder.embed_text(f"{ch_title} {content}")
                chunks.append({
                    "id": f"curated_{category}_{idx}",
                    "document_title": doc_title,
                    "title": ch_title,
                    "source": doc_source,
                    "category": category,
                    "content": content,
                    "metadata": ch.get("metadata", {}),
                    "embedding": emb,
                    "citation": f"[{doc_source} — {ch_title}]",
                })

        VectorRepository._IN_MEMORY_CHUNKS = chunks
        logger.info("VectorRepository initialized %d in-memory fashion knowledge chunks.", len(chunks))

    def search_similar_chunks(
        self,
        query: str,
        category: Optional[str] = None,
        top_k: int = 4,
        similarity_threshold: float = 0.20,
    ) -> List[Dict[str, Any]]:
        """
        Retrieves top-k fashion knowledge chunks semantically matching query.
        Applies similarity threshold filtering and optional category narrowing.
        """
        if not query or not query.strip():
            return []

        query_embedding = self.embedder.embed_text(query)

        # 1. Try DB retrieval if table exists and has rows (auto-seeding once if empty)
        if self._has_db_table():
            try:
                q = self.db.query(FashionKnowledgeChunk).join(FashionKnowledgeDocument)
                if category:
                    q = q.filter(FashionKnowledgeChunk.category == category)
                db_chunks = q.all()
                if not db_chunks and not category:
                    try:
                        from app.services.ai.knowledge_ingestion_service import KnowledgeIngestionService
                        KnowledgeIngestionService(self.db).sync_curated_knowledge()
                        db_chunks = self.db.query(FashionKnowledgeChunk).join(FashionKnowledgeDocument).all()
                    except Exception:
                        db_chunks = []
                if db_chunks:
                    scored_db: List[Dict[str, Any]] = []
                    for c in db_chunks:
                        if not c.embedding or len(c.embedding) != len(query_embedding):
                            continue
                        sim = cosine_similarity(query_embedding, c.embedding)
                        boost = _keyword_overlap_boost(query, c.title or "", c.content or "", c.chunk_metadata)
                        score = min(1.0, sim + boost)
                        if sim >= similarity_threshold or (sim >= similarity_threshold * 0.7 and boost >= 0.06):
                            source = c.document.source if c.document else "TailorBird Guild"
                            scored_db.append({
                                "id": str(c.id),
                                "document_title": c.document.title if c.document else "",
                                "title": c.title or "",
                                "source": source,
                                "category": c.category or "",
                                "content": c.content,
                                "metadata": c.chunk_metadata or {},
                                "score": round(score, 4),
                                "citation": f"[{source} — {c.title}]",
                            })
                    if scored_db:
                        scored_db.sort(key=lambda x: x["score"], reverse=True)
                        return scored_db[:top_k]
            except Exception as e:
                logger.warning("DB chunk query error, falling back to memory: %s", str(e))

        # 2. Resilient In-Memory Vector Search (with lexical/metadata tie-breaking & dim match)
        scored_memory: List[Dict[str, Any]] = []
        for ch in (VectorRepository._IN_MEMORY_CHUNKS or []):
            if category and ch.get("category") != category:
                continue
            emb = ch.get("embedding")
            if not emb or len(emb) != len(query_embedding):
                continue
            sim = cosine_similarity(query_embedding, emb)
            boost = _keyword_overlap_boost(query, ch.get("title", ""), ch.get("content", ""), ch.get("metadata"))
            score = min(1.0, sim + boost)
            if sim >= similarity_threshold or (sim >= similarity_threshold * 0.7 and boost >= 0.06):
                scored_memory.append({
                    "id": ch["id"],
                    "document_title": ch["document_title"],
                    "title": ch["title"],
                    "source": ch["source"],
                    "category": ch["category"],
                    "content": ch["content"],
                    "metadata": ch["metadata"],
                    "score": round(score, 4),
                    "citation": ch["citation"],
                })

        scored_memory.sort(key=lambda x: x["score"], reverse=True)
        return scored_memory[:top_k]

    def list_knowledge_sources(self) -> List[Dict[str, Any]]:
        """Returns all knowledge documents and topics currently indexed."""
        sources: List[Dict[str, Any]] = []
        seen = set()
        for doc in CURATED_FASHION_DOCUMENTS:
            title = doc.get("title", "")
            if title not in seen:
                seen.add(title)
                sources.append({
                    "title": title,
                    "category": doc.get("category"),
                    "source": doc.get("source"),
                    "summary": doc.get("summary"),
                    "chunk_count": len(doc.get("chunks", [])),
                })
        return sources
