"""Phase 4: AI Product Foundry tables.

Revision ID: 0007_phase4_product_foundry
Revises: 0006_phase3_virtual_company
Create Date: 2026-12-05 14:24:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0007_phase4_product_foundry"
down_revision: Union[str, None] = "0006_phase3_virtual_company"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "product_projects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("slug", sa.String(150), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("idea_summary", sa.Text(), nullable=False),
        sa.Column("current_stage", sa.String(60), nullable=False, server_default="idea_intake"),
        sa.Column("workspace_path", sa.String(500), nullable=False),
        sa.Column("git_initialized", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("status", sa.String(40), nullable=False, server_default="Active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "project_artifacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("product_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage", sa.String(60), nullable=False),
        sa.Column("artifact_type", sa.String(60), nullable=False, server_default="markdown"),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("file_path", sa.String(300), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by_agent_id", sa.String(36), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_project_artifacts_project_id", "project_artifacts", ["project_id"])

    op.create_table(
        "project_releases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("product_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.String(40), nullable=False, server_default="0.1.0"),
        sa.Column("release_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("test_evidence", sa.Text(), nullable=False, server_default=""),
        sa.Column("security_status", sa.String(40), nullable=False, server_default="reviewed"),
        sa.Column("approval_status", sa.String(40), nullable=False, server_default="Pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_project_releases_project_id", "project_releases", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_project_releases_project_id", table_name="project_releases")
    op.drop_table("project_releases")
    op.drop_index("ix_project_artifacts_project_id", table_name="project_artifacts")
    op.drop_table("project_artifacts")
    op.drop_table("product_projects")
