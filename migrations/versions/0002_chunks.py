"""Persist source-backed chunk metadata.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("chunks", sa.Column("repository_id", sa.String(64), nullable=True))
    op.add_column("chunks", sa.Column("symbol_id", sa.String(64), nullable=True))
    op.add_column("chunks", sa.Column("content_hash", sa.String(64), nullable=True))
    op.add_column("chunks", sa.Column("source_text", sa.Text(), nullable=True))
    op.add_column("chunks", sa.Column("identifiers", sa.JSON(), nullable=True))
    op.add_column("chunks", sa.Column("parent_scope", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_chunks_repository_id", "chunks", "repositories", ["repository_id"], ["id"]
    )
    op.create_foreign_key("fk_chunks_symbol_id", "chunks", "graph_nodes", ["symbol_id"], ["id"])
    op.create_index("ix_chunks_repository_id", "chunks", ["repository_id"])
    op.create_index("ix_chunks_symbol_id", "chunks", ["symbol_id"])


def downgrade():
    op.drop_index("ix_chunks_symbol_id", table_name="chunks")
    op.drop_index("ix_chunks_repository_id", table_name="chunks")
    op.drop_constraint("fk_chunks_symbol_id", "chunks", type_="foreignkey")
    op.drop_constraint("fk_chunks_repository_id", "chunks", type_="foreignkey")
    for column in (
        "parent_scope",
        "identifiers",
        "source_text",
        "content_hash",
        "symbol_id",
        "repository_id",
    ):
        op.drop_column("chunks", column)
