"""
TailorBird Fashion Knowledge Base Models.
Stores curated fashion styling principles, capsule wardrobe frameworks, color harmony rules,
fabric characteristics, and dress codes for RAG semantic retrieval.
Embeddings are stored in JSONB for universal PostgreSQL compatibility (including Neon DB without pgvector superuser permissions).
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, DateTime, Text, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base


class FashionKnowledgeDocument(Base):
    """
    Source document / guideline in the TailorBird Fashion Editorial Knowledge Base.
    """
    __tablename__ = "fashion_knowledge_documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), nullable=False, index=True)
    category = Column(String(100), nullable=False, index=True)  # capsule_wardrobe, color_theory, dress_codes, fabric_care, shopping_principles
    source = Column(String(255), nullable=False)  # e.g., "TailorBird Editorial Guild", "International Menswear Institute"
    version = Column(String(50), default="1.0", nullable=False)
    summary = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    chunks = relationship("FashionKnowledgeChunk", back_populates="document", cascade="all, delete-orphan", lazy="selectin")

    def __repr__(self) -> str:
        return f"<FashionKnowledgeDocument(id={self.id}, title='{self.title}', category='{self.category}')>"


class FashionKnowledgeChunk(Base):
    """
    Fine-grained semantic chunk extracted from a fashion knowledge document.
    Stores the textual insight, chunk index, dense vector embedding (JSONB float array), and metadata.
    """
    __tablename__ = "fashion_knowledge_chunks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("fashion_knowledge_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False, default=0)
    title = Column(String(255), nullable=True)
    content = Column(Text, nullable=False)
    token_count = Column(Integer, default=0, nullable=False)
    category = Column(String(100), nullable=True, index=True)

    # Embedding vector: JSONB list of floats, e.g. [0.012, -0.045, ...]
    # Universal compatibility: works across standard PostgreSQL & Neon without requiring vector extension superuser grants
    embedding = Column(JSONB, nullable=True)

    # Rich metadata: tags, keywords, suggested categories, formal formality level, applicable occasions
    chunk_metadata = Column(JSONB, nullable=True, default=dict)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    document = relationship("FashionKnowledgeDocument", back_populates="chunks")

    __table_args__ = (
        Index("idx_knowledge_chunks_cat_doc", "category", "document_id"),
    )

    def __repr__(self) -> str:
        return f"<FashionKnowledgeChunk(id={self.id}, doc={self.document_id}, idx={self.chunk_index})>"
