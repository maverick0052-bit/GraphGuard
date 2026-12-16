"""Persist bounded model attempts, including failed calls.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "planning_runs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("initial_bundle_id", sa.String(64), sa.ForeignKey("evidence_bundles.id"), nullable=False),
        sa.Column("final_bundle_id", sa.String(64), sa.ForeignKey("evidence_bundles.id"), nullable=True),
        sa.Column("workspace_snapshot_id", sa.String(64), sa.ForeignKey("workspace_snapshots.id"), nullable=False),
        sa.Column("plan_id", sa.String(64), sa.ForeignKey("plans.id"), nullable=True),
        sa.Column("provider", sa.String(128), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("attempts", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for column in ("initial_bundle_id", "workspace_snapshot_id"):
        op.create_index(f"ix_planning_runs_{column}", "planning_runs", [column])


def downgrade():
    op.drop_table("planning_runs")
