"""Persist the exact serialized evidence bundle input.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("evidence_bundles", sa.Column("rendered_input", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("evidence_bundles", "rendered_input")
