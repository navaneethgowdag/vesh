"""create fashion knowledge tables

Revision ID: r7h5481k2i0e
Revises: q6g4370j1h9d
Create Date: 2026-11-23

Creates tables for TailorBird Fashion Knowledge Base and RAG system:
- fashion_knowledge_documents
- fashion_knowledge_chunks (with JSONB embedding column for universal Neon DB compatibility)
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'r7h5481k2i0e'
down_revision: Union[str, None] = 'q6g4370j1h9d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create fashion_knowledge_documents table
    op.create_table(
        'fashion_knowledge_documents',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('category', sa.String(length=100), nullable=False),
        sa.Column('source', sa.String(length=255), nullable=False),
        sa.Column('version', sa.String(length=50), nullable=False, server_default='1.0'),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('idx_fashion_docs_category', 'fashion_knowledge_documents', ['category'])
    op.create_index('idx_fashion_docs_title', 'fashion_knowledge_documents', ['title'])

    # 2. Create fashion_knowledge_chunks table
    op.create_table(
        'fashion_knowledge_chunks',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('fashion_knowledge_documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('chunk_index', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('title', sa.String(length=255), nullable=True),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('token_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('category', sa.String(length=100), nullable=True),
        sa.Column('embedding', postgresql.JSONB(), nullable=True),
        sa.Column('chunk_metadata', postgresql.JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index('idx_knowledge_chunks_doc_id', 'fashion_knowledge_chunks', ['document_id'])
    op.create_index('idx_knowledge_chunks_category', 'fashion_knowledge_chunks', ['category'])
    op.create_index('idx_knowledge_chunks_cat_doc', 'fashion_knowledge_chunks', ['category', 'document_id'])


def downgrade() -> None:
    op.drop_table('fashion_knowledge_chunks')
    op.drop_table('fashion_knowledge_documents')
