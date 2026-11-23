"""
TailorBird Fashion Knowledge Ingestion Service.
Ingests, chunks, and embeds fashion styling documents into the database or memory index.
"""

import logging
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import inspect

from app.models.fashion_knowledge import FashionKnowledgeDocument, FashionKnowledgeChunk
from app.services.ai.embedding_provider import get_embedding_provider
from app.services.ai.fashion_knowledge_corpus import CURATED_FASHION_DOCUMENTS

logger = logging.getLogger(__name__)


class KnowledgeIngestionService:
    def __init__(self, db: Session):
        self.db = db
        self.embedder = get_embedding_provider()

    def sync_curated_knowledge(self) -> Dict[str, Any]:
        """
        Synchronizes CURATED_FASHION_DOCUMENTS into the database if the tables exist.
        Returns ingestion summary statistics.
        """
        try:
            insp = inspect(self.db.bind)
            table_names = insp.get_table_names()
            if "fashion_knowledge_documents" not in table_names or "fashion_knowledge_chunks" not in table_names:
                logger.info("Fashion knowledge DB tables do not exist yet; using in-memory vector index.")
                return {
                    "status": "in_memory_only",
                    "documents_count": len(CURATED_FASHION_DOCUMENTS),
                    "chunks_count": sum(len(d.get("chunks", [])) for d in CURATED_FASHION_DOCUMENTS),
                    "db_persisted": False,
                }

            docs_added = 0
            chunks_added = 0

            for doc_data in CURATED_FASHION_DOCUMENTS:
                title = doc_data["title"]
                existing_doc = self.db.query(FashionKnowledgeDocument).filter(FashionKnowledgeDocument.title == title).first()
                if not existing_doc:
                    existing_doc = FashionKnowledgeDocument(
                        title=title,
                        category=doc_data.get("category", "general"),
                        source=doc_data.get("source", "TailorBird Editorial Guild"),
                        version=doc_data.get("version", "1.0"),
                        summary=doc_data.get("summary", ""),
                    )
                    self.db.add(existing_doc)
                    self.db.flush()
                    docs_added += 1

                # Sync chunks
                for idx, chunk_data in enumerate(doc_data.get("chunks", [])):
                    ch_title = chunk_data.get("title", f"{title} (Part {idx + 1})")
                    existing_chunk = (
                        self.db.query(FashionKnowledgeChunk)
                        .filter(
                            FashionKnowledgeChunk.document_id == existing_doc.id,
                            FashionKnowledgeChunk.chunk_index == idx,
                        )
                        .first()
                    )
                    if not existing_chunk:
                        content = chunk_data.get("content", "")
                        emb = self.embedder.embed_text(f"{ch_title} {content}")
                        new_chunk = FashionKnowledgeChunk(
                            document_id=existing_doc.id,
                            chunk_index=idx,
                            title=ch_title,
                            content=content,
                            token_count=len(content.split()),
                            category=doc_data.get("category", "general"),
                            embedding=emb,
                            chunk_metadata=chunk_data.get("metadata", {}),
                        )
                        self.db.add(new_chunk)
                        chunks_added += 1

            self.db.commit()
            return {
                "status": "synced_to_db",
                "documents_added": docs_added,
                "chunks_added": chunks_added,
                "db_persisted": True,
            }
        except Exception as e:
            self.db.rollback()
            logger.error("Failed to sync knowledge to DB: %s", str(e))
            return {
                "status": "error",
                "message": str(e),
                "db_persisted": False,
            }
