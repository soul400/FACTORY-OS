"""B6.6 controlled employee transfer and secondment mobility tables.

Revision ID: 0024_b6_6_employee_mobility
Revises: 0023_b6_5_1_terminal_cancel
Create Date: 2026-12-26
"""

from alembic import op
import sqlalchemy as sa


revision = "0024_b6_6_employee_mobility"
down_revision = "0023_b6_5_1_terminal_cancel"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "employee_mobility_requests",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("mobility_type", sa.String(32), nullable=False),
        sa.Column("employee_id", sa.String(64), nullable=False),
        sa.Column("revision_id", sa.String(64), sa.ForeignKey("employee_revisions.id"), nullable=False),
        sa.Column("source_company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("source_assignment_id", sa.String(64), sa.ForeignKey("company_assignments.id"), nullable=False),
        sa.Column("source_agreement_id", sa.String(64), sa.ForeignKey("placement_agreements.id"), nullable=True),
        sa.Column("destination_company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("destination_unit_id", sa.String(64), nullable=False),
        sa.Column("destination_role", sa.String(120), nullable=False),
        sa.Column("destination_cost_center_id", sa.String(64), sa.ForeignKey("company_cost_centers.id"), nullable=False),
        sa.Column("recruitment_request_id", sa.String(64), nullable=True),
        sa.Column("reserved_amount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("capacity_share", sa.Integer, nullable=False, server_default="1"),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="PendingSourceApproval"),
        sa.Column("requested_by", sa.String(120), nullable=False),
        sa.Column("destination_assignment_id", sa.String(64), sa.ForeignKey("company_assignments.id"), nullable=True),
        sa.Column("destination_agreement_id", sa.String(64), sa.ForeignKey("placement_agreements.id"), nullable=True),
        sa.Column("return_reason", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("source_company_id <> destination_company_id", name="ck_mobility_diff_companies"),
        sa.CheckConstraint("mobility_type IN ('PermanentTransfer', 'TemporarySecondment')", name="ck_mobility_type"),
        sa.CheckConstraint("reserved_amount >= 0", name="ck_mobility_reserved_nonneg"),
    )
    op.create_index("ix_mobility_req_employee", "employee_mobility_requests", ["employee_id"])
    op.create_index("ix_mobility_req_status", "employee_mobility_requests", ["status"])

    op.create_table(
        "employee_mobility_approvals",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("mobility_request_id", sa.String(64), sa.ForeignKey("employee_mobility_requests.id"), nullable=False),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("side", sa.String(16), nullable=False),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("reviewer_id", sa.String(120), nullable=False),
        sa.Column("reason", sa.Text, nullable=False, server_default=""),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("mobility_request_id", "side", name="uq_mobility_approval_side"),
    )

    op.create_table(
        "employee_mobility_agreements",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("mobility_request_id", sa.String(64), sa.ForeignKey("employee_mobility_requests.id"), nullable=False, unique=True),
        sa.Column("mobility_type", sa.String(32), nullable=False),
        sa.Column("employee_id", sa.String(64), nullable=False),
        sa.Column("revision_id", sa.String(64), sa.ForeignKey("employee_revisions.id"), nullable=False),
        sa.Column("source_company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("destination_company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="Active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "employee_mobility_events",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("mobility_request_id", sa.String(64), sa.ForeignKey("employee_mobility_requests.id"), nullable=False),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("actor_id", sa.String(120), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=True),
        sa.Column("details", sa.JSON, nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION mobility_immutable_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Mobility approval and event records are immutable' USING ERRCODE = '23514';
        END;
        $$;
        CREATE TRIGGER trg_mobility_approvals_immutable
            BEFORE UPDATE OR DELETE ON employee_mobility_approvals
            FOR EACH ROW EXECUTE FUNCTION mobility_immutable_guard();
        CREATE TRIGGER trg_mobility_events_immutable
            BEFORE UPDATE OR DELETE ON employee_mobility_events
            FOR EACH ROW EXECUTE FUNCTION mobility_immutable_guard();
        """
    )


def downgrade() -> None:
    conn = op.get_bind()
    cnt = conn.execute(sa.text("SELECT count(*) FROM employee_mobility_requests")).scalar_one()
    if cnt > 0:
        raise RuntimeError("Refusing downgrade: employee_mobility_requests contains historical records")
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_mobility_events_immutable ON employee_mobility_events;
        DROP TRIGGER IF EXISTS trg_mobility_approvals_immutable ON employee_mobility_approvals;
        DROP FUNCTION IF EXISTS mobility_immutable_guard();
        """
    )
    op.drop_table("employee_mobility_events")
    op.drop_table("employee_mobility_agreements")
    op.drop_table("employee_mobility_approvals")
    op.drop_index("ix_mobility_req_status", table_name="employee_mobility_requests")
    op.drop_index("ix_mobility_req_employee", table_name="employee_mobility_requests")
    op.drop_table("employee_mobility_requests")
