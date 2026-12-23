"""B6.3 operational placement, capacity windows, and company accounting holds."""

from alembic import op
import sqlalchemy as sa

revision = "0017_b6_3_operational_placement"
down_revision = "0016_talent_matching_recruitment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "company_cost_centers",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("allocated_budget", sa.Float(), nullable=False, server_default="0"),
        sa.Column("reserved_budget", sa.Float(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(16), nullable=False, server_default="USD"),
        sa.Column("status", sa.String(32), nullable=False, server_default="Active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_company_cost_centers_company_id", "company_cost_centers", ["company_id"])

    op.create_table(
        "placement_requests",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("unit_id", sa.String(64), nullable=False),
        sa.Column("recruitment_request_id", sa.String(64), nullable=False),
        sa.Column("candidate_employee_id", sa.String(64), nullable=False),
        sa.Column("candidate_revision_id", sa.String(64), nullable=False),
        sa.Column("cost_center_id", sa.String(64), sa.ForeignKey("company_cost_centers.id"), nullable=False),
        sa.Column("requested_by", sa.String(120), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reserved_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(32), nullable=False, server_default="PendingApproval"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_placement_requests_company_id", "placement_requests", ["company_id"])
    op.create_index("ix_placement_requests_candidate", "placement_requests", ["candidate_employee_id"])

    op.create_table(
        "placement_authorizations",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("placement_request_id", sa.String(64), sa.ForeignKey("placement_requests.id"), unique=True, nullable=False),
        sa.Column("reviewer_id", sa.String(120), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "placement_agreements",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("placement_request_id", sa.String(64), sa.ForeignKey("placement_requests.id"), unique=True, nullable=False),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("candidate_employee_id", sa.String(64), nullable=False),
        sa.Column("assignment_id", sa.String(64), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="Active"),
        sa.Column("runtime_activation_authorized", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_placement_agreements_company_id", "placement_agreements", ["company_id"])

    op.create_table(
        "employee_capacity_windows",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("candidate_employee_id", sa.String(64), nullable=False),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("placement_request_id", sa.String(64), sa.ForeignKey("placement_requests.id"), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="Reserved"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_employee_capacity_windows_emp", "employee_capacity_windows", ["candidate_employee_id"])

    op.create_table(
        "company_accounting_holds",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("cost_center_id", sa.String(64), sa.ForeignKey("company_cost_centers.id"), nullable=False),
        sa.Column("placement_request_id", sa.String(64), sa.ForeignKey("placement_requests.id"), unique=True, nullable=False),
        sa.Column("amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(32), nullable=False, server_default="Held"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "placement_history",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("placement_request_id", sa.String(64), sa.ForeignKey("placement_requests.id"), nullable=False),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("actor_id", sa.String(120), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("placement_history")
    op.drop_table("company_accounting_holds")
    op.drop_index("ix_employee_capacity_windows_emp", table_name="employee_capacity_windows")
    op.drop_table("employee_capacity_windows")
    op.drop_index("ix_placement_agreements_company_id", table_name="placement_agreements")
    op.drop_table("placement_agreements")
    op.drop_table("placement_authorizations")
    op.drop_index("ix_placement_requests_candidate", table_name="placement_requests")
    op.drop_index("ix_placement_requests_company_id", table_name="placement_requests")
    op.drop_table("placement_requests")
    op.drop_index("ix_company_cost_centers_company_id", table_name="company_cost_centers")
    op.drop_table("company_cost_centers")
