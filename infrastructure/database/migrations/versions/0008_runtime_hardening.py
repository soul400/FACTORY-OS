"""Add runtime ownership, budgets, effect journal and operator sessions.

Revision ID: 0008_runtime_hardening
Revises: 0007_phase4_product_foundry
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_runtime_hardening"
down_revision = "0007_phase4_product_foundry"
branch_labels = None
depends_on = None

def upgrade():
    for name, typ in (
        ("lease_token", sa.String(36)), ("lease_expires_at", sa.DateTime(timezone=True)),
        ("heartbeat_at", sa.DateTime(timezone=True)), ("next_retry_at", sa.DateTime(timezone=True)),
        ("cancel_requested_at", sa.DateTime(timezone=True)), ("failure_category", sa.String(60)),
    ):
        op.add_column("tasks", sa.Column(name, typ))
    for name in ("lease_generation", "cumulative_prompt_tokens", "cumulative_completion_tokens",
                 "reserved_tokens", "iterations", "tool_calls"):
        op.add_column("tasks", sa.Column(name, sa.Integer(), nullable=False, server_default="0"))
    op.add_column("tasks", sa.Column("elapsed_seconds", sa.Float(), nullable=False, server_default="0"))
    op.create_index("ix_tasks_lease_expires_at", "tasks", ["lease_expires_at"])
    for name, default in (("max_prompt_tokens", 6144), ("max_completion_tokens", 2048), ("max_tool_calls", 5)):
        op.add_column("resource_budgets", sa.Column(name, sa.Integer(), nullable=False, server_default=str(default)))
    op.add_column("model_usage", sa.Column("usage_source", sa.String(20), nullable=False, server_default="actual"))
    op.add_column("model_usage", sa.Column("estimated_tokens", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("approval_requests", sa.Column("action_digest", sa.String(64)))
    op.add_column("approval_requests", sa.Column("consumed_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("password_hash", sa.String(256)))
    op.add_column("users", sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True)))
    op.create_table("user_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_table("tool_effects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("task_id", sa.String(36), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("action_digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("result", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("worker_heartbeats",
        sa.Column("worker_id", sa.String(120), primary_key=True),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    op.drop_table("worker_heartbeats")
    op.drop_table("tool_effects")
    op.drop_table("user_sessions")
    for name in ("locked_until", "failed_login_attempts", "password_hash"):
        op.drop_column("users", name)
    for name in ("consumed_at", "action_digest"):
        op.drop_column("approval_requests", name)
    for name in ("estimated_tokens", "usage_source"):
        op.drop_column("model_usage", name)
    for name in ("max_tool_calls", "max_completion_tokens", "max_prompt_tokens"):
        op.drop_column("resource_budgets", name)
    op.drop_index("ix_tasks_lease_expires_at", table_name="tasks")
    for name in ("elapsed_seconds", "tool_calls", "iterations", "reserved_tokens",
                 "cumulative_completion_tokens", "cumulative_prompt_tokens", "lease_generation",
                 "failure_category", "cancel_requested_at", "next_retry_at", "heartbeat_at",
                 "lease_expires_at", "lease_token"):
        op.drop_column("tasks", name)
