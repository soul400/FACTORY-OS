"""B6.6 controlled secondment extension governance.

Revision ID: 0025_b6_6_extension_gov
Revises: 0024_b6_6_employee_mobility
Create Date: 2026-12-27
"""

from alembic import op
import sqlalchemy as sa


revision = "0025_b6_6_extension_gov"
down_revision = "0024_b6_6_employee_mobility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "employee_mobility_extensions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("mobility_request_id", sa.String(64), sa.ForeignKey("employee_mobility_requests.id"), nullable=False),
        sa.Column("requested_by", sa.String(120), nullable=False),
        sa.Column("new_end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="PendingSourceApproval"),
        sa.Column("source_decision", sa.String(16), nullable=True),
        sa.Column("source_reviewer_id", sa.String(120), nullable=True),
        sa.Column("destination_decision", sa.String(16), nullable=True),
        sa.Column("destination_reviewer_id", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_mobility_ext_req", "employee_mobility_extensions", ["mobility_request_id"])


def downgrade() -> None:
    conn = op.get_bind()
    cnt = conn.execute(sa.text("SELECT count(*) FROM employee_mobility_extensions")).scalar_one()
    if cnt > 0:
        raise RuntimeError("Refusing downgrade: employee_mobility_extensions contains historical records")
    op.drop_index("ix_mobility_ext_req", table_name="employee_mobility_extensions")
    op.drop_table("employee_mobility_extensions")
