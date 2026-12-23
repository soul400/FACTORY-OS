"""B6.4 controlled CompanyAssignment linkage and database-level placement guards."""

from alembic import op
import sqlalchemy as sa

revision = "0019_b6_4_controlled_assignment"
down_revision = "0018_b6_3_1_placement_hardening"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "company_assignments",
        sa.Column(
            "placement_agreement_id",
            sa.String(64),
            sa.ForeignKey("placement_agreements.id"),
            nullable=True,
        ),
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_company_assignment_agreement "
        "ON company_assignments(placement_agreement_id) "
        "WHERE placement_agreement_id IS NOT NULL"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION foundry_assignment_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'UPDATE' THEN
            IF OLD.placement_agreement_id IS NOT NULL THEN
              IF NEW.company_id IS DISTINCT FROM OLD.company_id
                 OR NEW.agent_id IS DISTINCT FROM OLD.agent_id
                 OR NEW.version_id IS DISTINCT FROM OLD.version_id
                 OR NEW.technical_validation IS DISTINCT FROM OLD.technical_validation
                 OR NEW.placement_agreement_id IS DISTINCT FROM OLD.placement_agreement_id
                 OR NEW.role IS DISTINCT FROM OLD.role
                 OR NEW.instructions IS DISTINCT FROM OLD.instructions
                 OR NEW.allowed_tools::text IS DISTINCT FROM OLD.allowed_tools::text
                 OR NEW.permission_classes::text IS DISTINCT FROM OLD.permission_classes::text
                 OR NEW.max_tokens_per_task IS DISTINCT FROM OLD.max_tokens_per_task
                 OR NEW.max_tool_calls IS DISTINCT FROM OLD.max_tool_calls
                 OR NEW.max_duration_seconds IS DISTINCT FROM OLD.max_duration_seconds
                 OR NEW.manager_assignment_id IS DISTINCT FROM OLD.manager_assignment_id THEN
                RAISE EXCEPTION 'Placement assignment identity and permissions are immutable' USING ERRCODE = '23514';
              END IF;
              IF OLD.ended_at IS NOT NULL AND NEW.ended_at IS DISTINCT FROM OLD.ended_at THEN
                RAISE EXCEPTION 'Closed placement assignment cannot be reopened' USING ERRCODE = '23514';
              END IF;
            END IF;
            RETURN NEW;
          END IF;

          IF EXISTS(SELECT 1 FROM agents WHERE id = NEW.agent_id AND manufactured) THEN
            IF NEW.technical_validation THEN
              IF NOT EXISTS(
                SELECT 1 FROM employee_revisions e
                JOIN virtual_companies c ON c.id = e.company_id
                WHERE e.agent_version_id = NEW.version_id
                  AND e.agent_id = NEW.agent_id
                  AND e.company_id = NEW.company_id
                  AND c.scope_kind = 'INTERNAL_FACTORY'
              ) THEN
                RAISE EXCEPTION 'Manufactured employee requires internal technical assignment' USING ERRCODE = '23514';
              END IF;
            ELSE
              IF NEW.placement_agreement_id IS NULL OR NOT EXISTS(
                SELECT 1
                FROM placement_agreements pa
                JOIN placement_requests pr ON pr.id = pa.placement_request_id
                JOIN placement_authorizations pauth ON pauth.placement_request_id = pr.id
                JOIN employee_revisions er ON er.id = pr.candidate_revision_id
                WHERE pa.id = NEW.placement_agreement_id
                  AND pa.company_id = NEW.company_id
                  AND pa.status = 'Active'
                  AND pa.runtime_activation_authorized = FALSE
                  AND pr.company_id = NEW.company_id
                  AND pr.status = 'Approved'
                  AND pauth.decision = 'Approved'
                  AND pauth.reviewer_id <> pr.requested_by
                  AND er.employee_id = pr.candidate_employee_id
                  AND er.agent_id = NEW.agent_id
                  AND er.agent_version_id = NEW.version_id
                  AND er.state = 'TechnicallyValidated'
              ) THEN
                RAISE EXCEPTION 'Manufactured employee requires internal technical assignment' USING ERRCODE = '23514';
              END IF;
            END IF;
          ELSIF NEW.technical_validation THEN
            RAISE EXCEPTION 'Legacy assignment cannot impersonate validation' USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION placement_authorization_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'Placement authorization is immutable' USING ERRCODE = '23514';
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER trg_placement_authorization_immutable "
        "BEFORE UPDATE OR DELETE ON placement_authorizations "
        "FOR EACH ROW EXECUTE FUNCTION placement_authorization_guard()"
    )
    op.execute(
        """
        CREATE FUNCTION placement_agreement_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'Placement agreement cannot be deleted' USING ERRCODE = '23514';
          END IF;
          IF NEW.placement_request_id IS DISTINCT FROM OLD.placement_request_id
             OR NEW.company_id IS DISTINCT FROM OLD.company_id
             OR NEW.candidate_employee_id IS DISTINCT FROM OLD.candidate_employee_id
             OR NEW.runtime_activation_authorized IS DISTINCT FROM OLD.runtime_activation_authorized THEN
            RAISE EXCEPTION 'Placement agreement identity is immutable' USING ERRCODE = '23514';
          END IF;
          IF OLD.assignment_id IS NOT NULL AND NEW.assignment_id IS DISTINCT FROM OLD.assignment_id THEN
            RAISE EXCEPTION 'Placement agreement assignment_id cannot be reassigned' USING ERRCODE = '23514';
          END IF;
          IF OLD.status = 'Revoked' AND NEW.status IS DISTINCT FROM OLD.status THEN
            RAISE EXCEPTION 'Revoked placement agreement cannot be reopened' USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER trg_placement_agreement_immutable "
        "BEFORE UPDATE OR DELETE ON placement_agreements "
        "FOR EACH ROW EXECUTE FUNCTION placement_agreement_guard()"
    )


def downgrade() -> None:
    bind = op.get_bind()
    cnt = bind.execute(
        sa.text("SELECT count(*) FROM company_assignments WHERE placement_agreement_id IS NOT NULL")
    ).scalar_one()
    if cnt:
        raise RuntimeError("Refusing downgrade with populated B6.4 placement assignments")
    op.execute("DROP TRIGGER IF EXISTS trg_placement_agreement_immutable ON placement_agreements")
    op.execute("DROP FUNCTION IF EXISTS placement_agreement_guard()")
    op.execute("DROP TRIGGER IF EXISTS trg_placement_authorization_immutable ON placement_authorizations")
    op.execute("DROP FUNCTION IF EXISTS placement_authorization_guard()")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION foundry_assignment_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
          IF EXISTS(SELECT 1 FROM agents WHERE id=NEW.agent_id AND manufactured) THEN
            IF NOT NEW.technical_validation OR NOT EXISTS(SELECT 1 FROM employee_revisions e JOIN virtual_companies c ON c.id=e.company_id WHERE e.agent_version_id=NEW.version_id AND e.agent_id=NEW.agent_id AND e.company_id=NEW.company_id AND c.scope_kind='INTERNAL_FACTORY') THEN RAISE EXCEPTION 'Manufactured employee requires internal technical assignment' USING ERRCODE='23514'; END IF;
          ELSIF NEW.technical_validation THEN RAISE EXCEPTION 'Legacy assignment cannot impersonate validation' USING ERRCODE='23514'; END IF;
          RETURN NEW; END $$
        """
    )
    op.execute("DROP INDEX IF EXISTS uq_company_assignment_agreement")
    op.drop_column("company_assignments", "placement_agreement_id")
