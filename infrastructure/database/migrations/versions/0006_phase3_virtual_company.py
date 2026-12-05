"""Phase 3: Virtual Company Factory tables.

Revision ID: 0006_phase3_virtual_company
Revises: 0005_gate5_evaluations
Create Date: 2026-12-05 13:58:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0006_phase3_virtual_company"
down_revision: Union[str, None] = "0005_gate5_evaluations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "virtual_companies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False, unique=True),
        sa.Column("industry", sa.String(120), nullable=False, server_default="technology"),
        sa.Column("mission", sa.Text(), nullable=False, server_default=""),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("executive_agent_id", sa.String(36), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(40), nullable=False, server_default="Active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_virtual_companies_organization_id", "virtual_companies", ["organization_id"])

    op.create_table(
        "company_objectives",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("company_id", sa.String(36), sa.ForeignKey("virtual_companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(40), nullable=False, server_default="Active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_company_objectives_company_id", "company_objectives", ["company_id"])

    op.create_table(
        "company_kpis",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("company_id", sa.String(36), sa.ForeignKey("virtual_companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("objective_id", sa.String(36), sa.ForeignKey("company_objectives.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("target_value", sa.Float(), nullable=False, server_default="100"),
        sa.Column("current_value", sa.Float(), nullable=False, server_default="0"),
        sa.Column("unit", sa.String(40), nullable=False, server_default="%"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_company_kpis_company_id", "company_kpis", ["company_id"])

    op.create_table(
        "company_workflows",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("company_id", sa.String(36), sa.ForeignKey("virtual_companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("steps", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(40), nullable=False, server_default="Ready"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_company_workflows_company_id", "company_workflows", ["company_id"])


def downgrade() -> None:
    op.drop_index("ix_company_workflows_company_id", table_name="company_workflows")
    op.drop_table("company_workflows")
    op.drop_index("ix_company_kpis_company_id", table_name="company_kpis")
    op.drop_table("company_kpis")
    op.drop_index("ix_company_objectives_company_id", table_name="company_objectives")
    op.drop_table("company_objectives")
    op.drop_index("ix_virtual_companies_organization_id", table_name="virtual_companies")
    op.drop_table("virtual_companies")
