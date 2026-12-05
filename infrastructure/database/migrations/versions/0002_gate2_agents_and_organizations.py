"""Gate 2: Agent lifecycle/profile fields and Organization Engine tables.

Revision ID: 0002_gate2_agents_org
Revises: 0001_initial_phase1
Create Date: 2026-12-05 01:08:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0002_gate2_agents_org"
down_revision: Union[str, None] = "0001_initial_phase1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("personality", sa.Text(), nullable=False, server_default=""))
    op.add_column("agents", sa.Column("communication_style", sa.String(100), nullable=False, server_default="professional"))
    op.add_column("agents", sa.Column("goals", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("agents", sa.Column("lifecycle_status", sa.String(40), nullable=False, server_default="Active"))
    op.create_index("ix_agents_lifecycle_status", "agents", ["lifecycle_status"])

    op.create_table(
        "organizations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(40), nullable=False, server_default="Active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "departments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "name", name="uq_department_org_name"),
    )
    op.create_index("ix_departments_organization_id", "departments", ["organization_id"])

    op.create_table(
        "teams",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "name", name="uq_team_org_name"),
    )
    op.create_index("ix_teams_organization_id", "teams", ["organization_id"])
    op.create_index("ix_teams_department_id", "teams", ["department_id"])

    op.create_table(
        "positions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("level", sa.String(60), nullable=False, server_default="specialist"),
        sa.Column("is_manager", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_positions_organization_id", "positions", ["organization_id"])

    op.create_table(
        "reporting_relationships",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("manager_agent_id", sa.String(36), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subordinate_agent_id", sa.String(36), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relationship_type", sa.String(50), nullable=False, server_default="direct"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "manager_agent_id", "subordinate_agent_id", name="uq_reporting_edge"),
    )
    op.create_index("ix_reporting_relationships_organization_id", "reporting_relationships", ["organization_id"])

    op.create_table(
        "org_assignment_history",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_id", sa.String(36), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="SET NULL"), nullable=True),
        sa.Column("position_id", sa.String(36), sa.ForeignKey("positions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("changed_by", sa.String(120), nullable=False, server_default="operator"),
    )
    op.create_index("ix_org_assignment_history_organization_id", "org_assignment_history", ["organization_id"])
    op.create_index("ix_org_assignment_history_agent_id", "org_assignment_history", ["agent_id"])


def downgrade() -> None:
    op.drop_index("ix_org_assignment_history_agent_id", table_name="org_assignment_history")
    op.drop_index("ix_org_assignment_history_organization_id", table_name="org_assignment_history")
    op.drop_table("org_assignment_history")
    op.drop_index("ix_reporting_relationships_organization_id", table_name="reporting_relationships")
    op.drop_table("reporting_relationships")
    op.drop_index("ix_positions_organization_id", table_name="positions")
    op.drop_table("positions")
    op.drop_index("ix_teams_department_id", table_name="teams")
    op.drop_index("ix_teams_organization_id", table_name="teams")
    op.drop_table("teams")
    op.drop_index("ix_departments_organization_id", table_name="departments")
    op.drop_table("departments")
    op.drop_table("organizations")
    op.drop_index("ix_agents_lifecycle_status", table_name="agents")
    op.drop_column("agents", "lifecycle_status")
    op.drop_column("agents", "goals")
    op.drop_column("agents", "communication_style")
    op.drop_column("agents", "personality")
