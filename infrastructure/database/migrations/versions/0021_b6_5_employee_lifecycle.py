"""B6.5 controlled digital employee lifecycle: activation approvals, suspension, completion, and immutable audit."""

from alembic import op
import sqlalchemy as sa

revision = "0021_b6_5_employee_lifecycle"
down_revision = "0020_b6_4_1_agreement_hardening"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("placement_agreements", sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("placement_agreements", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "employee_lifecycle_activations",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("placement_agreement_id", sa.String(64), sa.ForeignKey("placement_agreements.id"), nullable=False),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("requested_by", sa.String(120), nullable=False),
        sa.Column("approved_by", sa.String(120), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("action_kind", sa.String(32), nullable=False, server_default="Activate"),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_emp_lifecycle_act_agreement", "employee_lifecycle_activations", ["placement_agreement_id"])

    op.create_table(
        "employee_lifecycle_events",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("placement_agreement_id", sa.String(64), sa.ForeignKey("placement_agreements.id"), nullable=False),
        sa.Column("company_id", sa.String(64), sa.ForeignKey("virtual_companies.id"), nullable=False),
        sa.Column("actor_id", sa.String(120), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_emp_lifecycle_evt_agreement", "employee_lifecycle_events", ["placement_agreement_id"])

    op.execute(
        """
        CREATE FUNCTION lifecycle_audit_immutable_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'Lifecycle audit and activation records are immutable' USING ERRCODE = '23514';
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER trg_emp_lifecycle_act_immutable "
        "BEFORE UPDATE OR DELETE ON employee_lifecycle_activations "
        "FOR EACH ROW EXECUTE FUNCTION lifecycle_audit_immutable_guard()"
    )
    op.execute(
        "CREATE TRIGGER trg_emp_lifecycle_evt_immutable "
        "BEFORE UPDATE OR DELETE ON employee_lifecycle_events "
        "FOR EACH ROW EXECUTE FUNCTION lifecycle_audit_immutable_guard()"
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION placement_agreement_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'Placement agreement cannot be deleted' USING ERRCODE = '23514';
          END IF;
          IF NEW.placement_request_id IS DISTINCT FROM OLD.placement_request_id
             OR NEW.company_id IS DISTINCT FROM OLD.company_id
             OR NEW.candidate_employee_id IS DISTINCT FROM OLD.candidate_employee_id THEN
            RAISE EXCEPTION 'Placement agreement identity is immutable' USING ERRCODE = '23514';
          END IF;
          IF OLD.assignment_id IS NOT NULL AND NEW.assignment_id IS DISTINCT FROM OLD.assignment_id THEN
            RAISE EXCEPTION 'Placement agreement assignment_id cannot be reassigned' USING ERRCODE = '23514';
          END IF;
          IF OLD.status IN ('Revoked', 'Completed') AND NEW.status IS DISTINCT FROM OLD.status THEN
            RAISE EXCEPTION 'Terminal placement agreement cannot be reopened' USING ERRCODE = '23514';
          END IF;
          IF NEW.status = 'Revoked' AND NEW.revoked_at IS NULL THEN
            RAISE EXCEPTION 'Revoked placement agreement requires revoked_at' USING ERRCODE = '23514';
          END IF;
          IF NEW.status = 'Active' AND NEW.revoked_at IS NOT NULL THEN
            RAISE EXCEPTION 'Active placement agreement cannot have revoked_at' USING ERRCODE = '23514';
          END IF;
          IF NEW.runtime_activation_authorized = TRUE AND OLD.runtime_activation_authorized = FALSE THEN
            IF NOT EXISTS (
              SELECT 1 FROM employee_lifecycle_activations a
              WHERE a.placement_agreement_id = NEW.id
                AND a.company_id = NEW.company_id
                AND a.decision = 'Approved'
                AND a.approved_by <> a.requested_by
            ) THEN
              RAISE EXCEPTION 'Runtime activation requires independent human approval' USING ERRCODE = '23514';
            END IF;
          END IF;
          RETURN NEW;
        END $$
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    cnt = bind.execute(sa.text("SELECT count(*) FROM employee_lifecycle_events")).scalar_one()
    if cnt:
        raise RuntimeError("Refusing downgrade with populated B6.5 lifecycle events")
    op.execute("DROP TRIGGER IF EXISTS trg_emp_lifecycle_evt_immutable ON employee_lifecycle_events")
    op.execute("DROP TRIGGER IF EXISTS trg_emp_lifecycle_act_immutable ON employee_lifecycle_activations")
    op.execute("DROP FUNCTION IF EXISTS lifecycle_audit_immutable_guard()")
    op.drop_index("ix_emp_lifecycle_evt_agreement", table_name="employee_lifecycle_events")
    op.drop_table("employee_lifecycle_events")
    op.drop_index("ix_emp_lifecycle_act_agreement", table_name="employee_lifecycle_activations")
    op.drop_table("employee_lifecycle_activations")
    op.drop_column("placement_agreements", "completed_at")
    op.drop_column("placement_agreements", "suspended_at")
