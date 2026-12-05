"""Gate 4: Multi-Agent Orchestration, delegation, dependencies, and handoffs.

Revision ID: 0004_gate4_orchestration
Revises: 0003_gate3_skills_memory
Create Date: 2026-12-05 13:12:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0004_gate4_orchestration"
down_revision: Union[str, None] = "0003_gate3_skills_memory"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("parent_task_id", sa.String(36), sa.ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True))
    op.add_column("tasks", sa.Column("delegated_by_agent_id", sa.String(36), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True))
    op.add_column("tasks", sa.Column("delegation_depth", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("tasks", sa.Column("handoff_contract", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("tasks", sa.Column("review_status", sa.String(40), nullable=False, server_default="none"))
    op.create_index("ix_tasks_parent_task_id", "tasks", ["parent_task_id"])

    op.create_table(
        "task_dependencies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("task_id", sa.String(36), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("depends_on_task_id", sa.String(36), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("task_id", "depends_on_task_id", name="uq_task_dependency"),
    )
    op.create_index("ix_task_dependencies_task_id", "task_dependencies", ["task_id"])
    op.create_index("ix_task_dependencies_depends_on_task_id", "task_dependencies", ["depends_on_task_id"])

    op.create_table(
        "task_handoffs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("task_id", sa.String(36), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_agent_id", sa.String(36), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("to_agent_id", sa.String(36), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("contract_payload", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("result_payload", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(40), nullable=False, server_default="Pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_task_handoffs_task_id", "task_handoffs", ["task_id"])


def downgrade() -> None:
    op.drop_index("ix_task_handoffs_task_id", table_name="task_handoffs")
    op.drop_table("task_handoffs")
    op.drop_index("ix_task_dependencies_depends_on_task_id", table_name="task_dependencies")
    op.drop_index("ix_task_dependencies_task_id", table_name="task_dependencies")
    op.drop_table("task_dependencies")
    op.drop_index("ix_tasks_parent_task_id", table_name="tasks")
    op.drop_column("tasks", "review_status")
    op.drop_column("tasks", "handoff_contract")
    op.drop_column("tasks", "delegation_depth")
    op.drop_column("tasks", "delegated_by_agent_id")
    op.drop_column("tasks", "parent_task_id")
